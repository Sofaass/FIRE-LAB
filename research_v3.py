from pathlib import Path
import json
import pandas as pd
import plotly.express as px
import streamlit as st

P = Path(__file__).parent / 'data' / 'v3'
@st.cache_data
def table(name):
    return pd.read_csv(P / name)
@st.cache_data
def zones():
    return json.loads((P / 'weather_zones.geojson').read_text())
def chart(fig):
    st.plotly_chart(fig, use_container_width=True)
def zone_map(df, col, title, score=False):
    fig = px.choropleth(df, geojson=zones(), locations='point_id', featureidkey='properties.point_id', color=col, color_continuous_scale='YlOrRd', range_color=(0,1) if score else None, title=title)
    fig.update_geos(fitbounds='locations', visible=False)
    fig.update_layout(height=480)
    chart(fig)
def region():
    st.header('Архивный мониторинг • 2024–2025')
    st.caption('NOAA-21 VIIRS, стандартный архив FIRMS, тип 0 — предполагаемые пожары растительности. Не число отдельных подтверждённых пожаров.')
    d=table('kostanay_fires_2024_2025.csv').copy(); d['acq_date']=pd.to_datetime(d.acq_date); d['month']=d.acq_date.dt.month
    year=st.radio('Год', ['2024','2025','Сравнение'], horizontal=True,key='v3_year'); month=st.selectbox('Месяц', [0,6,7,8],format_func=lambda x:{0:'Все лето',6:'Июнь',7:'Июль',8:'Август'}[x],key='v3_month')
    if month: d=d[d.month==month]
    years=[2024,2025] if year=='Сравнение' else [int(year)]
    cols=st.columns(len(years))
    for y,c in zip(years,cols):
        with c:
            a=d[d.year==y]; st.metric(f'Обнаружения • {y}',len(a))
            fig=px.scatter_geo(a,lat='latitude',lon='longitude',color='frp',hover_data=['acq_date','confidence'],title=str(y),color_continuous_scale='YlOrRd')
            fig.update_geos(projection_type='mercator',lataxis_range=[47.5,55.5],lonaxis_range=[59,69],showland=True,landcolor='#e9edf2'); fig.update_layout(height=450); chart(fig)
    monthly=d.groupby(['year','month']).size().reset_index(name='Обнаружения'); monthly['year']=monthly.year.astype(str); chart(px.bar(monthly,x='month',y='Обнаружения',color='year',barmode='group',title='Помесячная динамика'))
    s=table('spatial_temporal_dataset.csv'); s['time']=pd.to_datetime(s.time)
    if month: s=s[s.time.dt.month==month]
    for y in years:
        a=s[s.year==y].groupby('point_id',as_index=False).fire_detections.sum(); zone_map(a,'fire_detections',f'Активность по зонам • {y}')
    st.image(str(P/'weather_points_map.png')); st.caption('15 точек реанализа, не физические метеостанции. Разница между годами не доказывает рост числа реальных пожаров.')
def weather():
    st.header('Расширенный метеоанализ • 2024–2025')
    d=table('weather_complete_2024_2025.csv'); d['time']=pd.to_datetime(d.time)
    names={'temperature_2m_mean':'Температура, °C','relative_humidity_2m_mean':'Влажность воздуха, %','soil_moisture_0_to_7cm_mean':'Влажность почвы, м³/м³','precipitation_sum':'Осадки, мм','wind_speed_10m_max':'Ветер, км/ч','cloud_cover_mean':'Облачность, %','shortwave_radiation_sum':'Радиация, МДж/м²','temperature_2m_max':'Максимальная температура, °C','temperature_2m_min':'Минимальная температура, °C'}
    p=st.selectbox('Точка реанализа',sorted(d.point_id.unique()),key='v3_weather_point'); f=st.selectbox('Показатель',list(names),format_func=names.get,key='v3_weather_feature'); a=d[d.point_id==p].copy(); a['День']=a.time.dt.strftime('%m-%d'); a['Год']=a.year.astype(str); chart(px.line(a,x='День',y=f,color='Год',labels={f:names[f]},title=names[f])); st.caption('ERA5 и ERA5-Land; 2760 записей точка–день. Связи не доказывают причинность.')
    st.image(str(P/'group_importance.png')); st.caption('Встроенная важность Random Forest, не доля физического влияния погоды.')
def model():
    st.header('Model 3.0 • Random Forest')
    st.caption('Ретроспективная классификация наличия спутникового обнаружения в зоне на следующий день. Не оперативный прогноз пожара.')
    for c,(k,v) in zip(st.columns(4), [('Записей','2760'),('Зон','15'),('Recall','76,92%'),('Precision','4,42%')]): c.metric(k,v)
    d=table('site_predictions_v3.csv'); date=st.selectbox('Дата тестового периода',sorted(d.time.unique()),key='v3_test_date'); a=d[d.time==date]; field=st.radio('Слой карты',['model_score','fire_detections','model_prediction'],format_func=lambda x:{'model_score':'Оценка модели','fire_detections':'Фактические обнаружения','model_prediction':'Сигнал (порог 0,23)'}[x],horizontal=True,key='v3_layer'); zone_map(a,field,date,field!='fire_detections'); st.dataframe(a[['point_id','fire_detections','model_score','model_prediction']],hide_index=True); st.caption('Оценка модели не является калиброванной вероятностью. 216 ложных положительных сигналов и 3 пропуска на 420 записях.')
    st.subheader('Демонстрация обученной модели'); point=st.selectbox('Зона',sorted(a.point_id.unique()),key='v3_demo_zone'); row=a[a.point_id==point].iloc[0]; st.metric('Сохранённая оценка Random Forest',f'{row.model_score:.4f}'); st.write('Фактические обнаружения:',int(row.fire_detections))
    if st.button('Пересчитать оценку из сохранённых признаков',key='v3_recalc'):
        try:
            import joblib
            cfg=json.loads((P/'model_config.json').read_text()); ds=table('ml_dataset_v3.csv'); x=ds[(ds.time==date)&(ds.point_id==point)][cfg['features']]; m=joblib.load(P/'final_model_v3.joblib'); score=m.predict_proba(x)[0,1]; st.write(f'Пересчитанная оценка: {score:.4f}')
        except Exception as e: st.warning(f'Пересчёт недоступен: {e}. Сохранённые результаты доступны выше.')
    st.subheader('Сравнение методов'); st.dataframe(table('final_test_comparison.csv'),hide_index=True)
    for f in ['final_model_comparison.png','confusion_matrix_v3.png','precision_recall_curve.png','ablation_heatmap.png','threshold_selection.png','feature_importance_v3.png','permutation_importance.png']: st.image(str(P/f))
    st.caption('В тесте всего 13 положительных записей; важность перестановок нестабильна. Августовский период ранее исследовался.')
    with st.expander('История моделей 2.0 и 2.1'):
        st.write('Регрессия числа обнаружений; MAE нельзя напрямую сравнивать с AP классификации.'); st.image(str(P/'dataset_restoration.png')); st.dataframe(table('comparison_v20_v21.csv'),hide_index=True)
