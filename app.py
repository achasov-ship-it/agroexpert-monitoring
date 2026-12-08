import streamlit as st
import geopandas as gpd
import pandas as pd
import folium
from streamlit_folium import st_folium
import plotly.express as px
import zipfile
import io
import os

# Налаштування сторінки
st.set_page_config(
    page_title="Агроексперт | Супутниковий моніторинг",
    page_icon="🛰️",
    layout="wide"
)

# Заголовок та брендинг
st.title("🛰️ Система супутникового моніторингу посівів")
st.markdown(
    "**Освітня програма «Агрономія та цифровізація агросфери» • ТОВ «Агроексперт»**  \n"
    "Автоматизований аналіз вегетації (NDVI), вологозабезпеченості (NDMI) та стану ґрунту за даними Sentinel-2"
)

# Перевірка наявності актуальних даних
if not os.path.exists("fields_monitoring.gpkg"):
    st.error("Файл даних `fields_monitoring.gpkg` не знайдено. Спочатку запустіть `python monitor.py`.")
    st.stop()

@st.cache_data
def load_data():
    gdf = gpd.read_file("fields_monitoring.gpkg")
    return gdf

gdf = load_data()
report_date = gdf["Дата_звіту"].iloc[0] if "Дата_звіту" in gdf.columns else "Невідомо"

# Бічна панель фільтрів та експорту
with st.sidebar:
    st.header("⚙️ Панель керування")
    st.info(f"📅 **Дата супутникового зрізу:** {report_date}")
    
    # Фільтр за станом поля
    states = ["Усі поля"] + sorted(gdf["Стан_поля"].dropna().unique().tolist())
    selected_state = st.selectbox("Фільтр за станом посівів:", states)
    
    # Пошук конкретного поля
    field_list = ["Усі поля"] + gdf["Поле"].tolist()
    selected_field = st.selectbox("Перейти до поля:", field_list)
    
    st.divider()
    st.subheader("📥 Завантаження матеріалів")
    
    # Кнопка завантаження CSV для Excel
    if os.path.exists("report.csv"):
        with open("report.csv", "rb") as f_csv:
            st.download_button(
                label="📊 Завантажити таблицю (Excel / CSV)",
                data=f_csv,
                file_name=f"zvit_monitoring_{report_date}.csv",
                mime="text/csv",
                use_container_width=True
            )
    
    # Формування ZIP-архіву для QGIS (GPKG + QML)
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w") as zf:
        if os.path.exists("fields_monitoring.gpkg"):
            zf.write("fields_monitoring.gpkg")
        if os.path.exists("fields_monitoring.qml"):
            zf.write("fields_monitoring.qml")
    
    st.download_button(
        label="🗺️ Завантажити ГІС-пакет для QGIS (.zip)",
        data=zip_buffer.getvalue(),
        file_name=f"qgis_agroexpert_{report_date}.zip",
        mime="application/zip",
        use_container_width=True
    )

# Застосування фільтрів
filtered_gdf = gdf.copy()
if selected_state != "Усі поля":
    filtered_gdf = filtered_gdf[filtered_gdf["Стан_поля"] == selected_state]
if selected_field != "Усі поля":
    filtered_gdf = filtered_gdf[filtered_gdf["Поле"] == selected_field]

# Верхній блок KPI-показників
col1, col2, col3, col4 = st.columns(4)
col1.metric("Кількість полів у вибірці", f"{len(filtered_gdf)} шт.")
col2.metric("Загальна площа", f"{filtered_gdf['Площа_га'].sum():.1f} га")
col3.metric("Середній індекс NDVI", f"{filtered_gdf['NDVI_серед'].mean():.2f}")
col4.metric("Опади за 30 діб (CHIRPS)", f"{filtered_gdf['Опади_30д_мм'].mean():.1f} мм")

st.divider()

# Основна робоча зона: Інтерактивна карта + Аналітика
map_col, chart_col = st.columns([1.4, 1])

with map_col:
    st.subheader("🗺️ Інтерактивна карта полів (Sentinel-2)")
    
    # Центр карти
    bounds = filtered_gdf.total_bounds
    center_lat = (bounds[1] + bounds[3]) / 2
    center_lon = (bounds[0] + bounds[2]) / 2
    
    m = folium.Map(location=[center_lat, center_lon], zoom_start=12, tiles=None)
    
    # Супутникова підкладка Esri World Imagery
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri",
        name="Супутниковий знімок (Esri)",
        overlay=False,
        control=True
    ).add_to(m)
    
    folium.TileLayer("OpenStreetMap", name="Карта доріг (OSM)").add_to(m)

    # Функція розфарбовки полігонів по NDVI
    def get_color(ndvi):
        if pd.isna(ndvi):
            return "#808080"
        elif ndvi >= 0.45:
            return "#1a9850"
        elif ndvi >= 0.24:
            return "#fee08b"
        elif ndvi >= 0.12:
            return "#fd8d3c"
        else:
            return "#bd0026"

    folium.GeoJson(
        filtered_gdf,
        name="Контури полів (NDVI)",
        style_function=lambda feature: {
            "fillColor": get_color(feature["properties"]["NDVI_серед"]),
            "color": "#111111",
            "weight": 1.2,
            "fillOpacity": 0.72,
        },
        tooltip=folium.GeoJsonTooltip(
            fields=["Поле", "Площа_га", "NDVI_серед", "NDMI_серед", "BSI_серед", "Стан_поля"],
            aliases=["Ділянка:", "Площа (га):", "NDVI середній:", "Вологість (NDMI):", "Відкритий ґрунт (BSI):", "Агрономічний стан:"],
            localize=True,
            sticky=False
        )
    ).add_to(m)

    folium.LayerControl().add_to(m)
    st_folium(m, width=None, height=520, returned_objects=[])

with chart_col:
    st.subheader("📈 Розподіл площ за станом посівів")
    state_summary = gdf.groupby("Стан_поля", as_index=False)["Площа_га"].sum()
    fig_pie = px.pie(
        state_summary,
        values="Площа_га",
        names="Стан_поля",
        hole=0.4,
        color="Стан_поля",
        color_discrete_map={
            "Активна вегетація (висока біомаса)": "#1a9850",
            "Озимі культури / багаторічні трави": "#fee08b",
            "Стерня / пізні сходи": "#fd8d3c",
            "Відкритий ґрунт (зяб / пар)": "#bd0026",
            "Немає даних (хмари/сніг)": "#808080"
        }
    )
    fig_pie.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=250, showlegend=True)
    st.plotly_chart(fig_pie, use_container_width=True)

    st.subheader("💧 Вегетація (NDVI) vs Вологість (NDMI)")
    fig_scatter = px.scatter(
        filtered_gdf,
        x="NDVI_серед",
        y="NDMI_серед",
        size="Площа_га",
        color="Стан_поля",
        hover_name="Поле",
        labels={"NDVI_серед": "Індекс вегетації (NDVI)", "NDMI_серед": "Індекс вологості (NDMI)"}
    )
    fig_scatter.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=240, showlegend=False)
    st.plotly_chart(fig_scatter, use_container_width=True)

# Нижня таблиця даних
st.subheader("📋 Агрономічна відомість полів")
display_cols = ["Поле", "Площа_га", "NDVI_серед", "NDVI_мед", "NDMI_серед", "BSI_серед", "Опади_30д_мм", "Стан_поля"]
st.dataframe(
    filtered_gdf[display_cols].sort_values(by="NDVI_серед", ascending=False),
    use_container_width=True,
    hide_index=True
)