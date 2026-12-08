import ee
import geopandas as gpd
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime, timedelta, timezone

# 1. Авторизація в Google Earth Engine через сервісний акаунт
SERVICE_ACCOUNT = 'gee-monitor-bot@ree-achasov.iam.gserviceaccount.com'
KEY_FILE = 'gee-key.json'

print("Підключення до Google Earth Engine...")
credentials = ee.ServiceAccountCredentials(SERVICE_ACCOUNT, KEY_FILE)
ee.Initialize(credentials, project='ree-achasov')

# 2. Завантаження контурів полів та розрахунок площі (UTM zone 37N для Харківської обл.)
gdf = gpd.read_file('fields.geojson')
gdf['Номер'] = [i + 1 for i in range(len(gdf))]
gdf['Поле'] = [f'Поле_{i+1}' for i in range(len(gdf))]

gdf_utm = gdf.to_crs(epsg=32637)
gdf['Площа_га'] = (gdf_utm.geometry.area / 10000).round(2)

# Переведення геометрії у формат Earth Engine
features = []
for idx, row in gdf.iterrows():
    geom = ee.Geometry(row.geometry.__geo_interface__)
    feat = ee.Feature(geom, {'Поле': row['Поле'], 'Площа_га': row['Площа_га']})
    features.append(feat)
fc = ee.FeatureCollection(features)

# 3. Пошук знімків Sentinel-2 з маскою хмар (14 днів, за потреби — 30 днів)
end_date = datetime.now(timezone.utc)

def get_s2_composite(days_back):
    start_date = end_date - timedelta(days=days_back)
    s2_sr = (ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
             .filterBounds(fc)
             .filterDate(start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d')))
    s2_clouds = (ee.ImageCollection('COPERNICUS/S2_CLOUD_PROBABILITY')
                 .filterBounds(fc)
                 .filterDate(start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d')))
    
    joined = ee.Join.saveFirst('cloud_mask').apply(
        primary=s2_sr,
        secondary=s2_clouds,
        condition=ee.Filter.equals(leftField='system:index', rightField='system:index')
    )
    
    def mask_and_indices(img):
        img = ee.Image(img)
        cloud_prob = ee.Image(img.get('cloud_mask')).select('probability')
        mask = cloud_prob.lt(40)
        img_masked = img.updateMask(mask)
        
        ndvi = img_masked.normalizedDifference(['B8', 'B4']).rename('NDVI')
        ndmi = img_masked.normalizedDifference(['B8', 'B11']).rename('NDMI')
        bsi = img_masked.expression(
            '((B11 + B4) - (B8 + B2)) / ((B11 + B4) + (B8 + B2))',
            {
                'B11': img_masked.select('B11'),
                'B4': img_masked.select('B4'),
                'B8': img_masked.select('B8'),
                'B2': img_masked.select('B2')
            }
        ).rename('BSI')
        return img_masked.addBands([ndvi, ndmi, bsi])

    collection = ee.ImageCollection(joined).map(mask_and_indices)
    return collection.median(), collection.size().getInfo()

composite, count = get_s2_composite(14)
window_days = 14
if count == 0:
    print("За 14 днів безхмарних знімків не знайдено, розширюю вікно до 30 днів...")
    composite, count = get_s2_composite(30)
    window_days = 30

print(f"Знайдено знімків Sentinel-2 за {window_days} діб: {count}")

# 4. Розрахунок опадів за останні 30 діб (ERA5-Land) по центроїду кожного поля
era_start = (end_date - timedelta(days=30)).strftime('%Y-%m-%d')
precip_30d = (ee.ImageCollection('ECMWF/ERA5_LAND/DAILY_AGGR')
              .filterDate(era_start, end_date.strftime('%Y-%m-%d'))
              .select('total_precipitation_sum')
              .sum()
              .multiply(1000)
              .rename('Precip_30d_mm'))

reducer = ee.Reducer.mean().combine(reducer2=ee.Reducer.median(), sharedInputs=True)
stats_spectral = composite.select(['NDVI', 'NDMI', 'BSI']).reduceRegions(collection=fc, reducer=reducer, scale=10).getInfo()

fc_centroids = fc.map(lambda f: f.centroid(maxError=10))
stats_precip = precip_30d.reduceRegions(collection=fc_centroids, reducer=ee.Reducer.first(), scale=11132).getInfo()

precip_map = {f['properties']['Поле']: f['properties'].get('first') for f in stats_precip['features']}

# Функція агрономічної інтерпретації стану поля
def classify_state(ndvi):
    if ndvi is None:
        return "Немає даних (хмари/сніг)"
    elif ndvi >= 0.45:
        return "Активна вегетація (висока біомаса)"
    elif ndvi >= 0.24:
        return "Озимі культури / багаторічні трави"
    elif ndvi >= 0.12:
        return "Стерня / пізні сходи"
    else:
        return "Відкритий ґрунт (зяб / пар)"

# 5. Збірка українського звіту
report_date_str = end_date.strftime('%Y-%m-%d')
rows = []
for f in stats_spectral['features']:
    p = f['properties']
    field_name = p.get('Поле')
    ndvi_mean = round(p['NDVI_mean'], 3) if p.get('NDVI_mean') is not None else None
    precip_val = precip_map.get(field_name)
    rows.append({
        'Поле': field_name,
        'Площа_га': p.get('Площа_га'),
        'NDVI_серед': ndvi_mean,
        'NDVI_мед': round(p['NDVI_median'], 3) if p.get('NDVI_median') is not None else None,
        'NDMI_серед': round(p['NDMI_mean'], 3) if p.get('NDMI_mean') is not None else None,
        'BSI_серед': round(p['BSI_mean'], 3) if p.get('BSI_mean') is not None else None,
        'Опади_30д_мм': round(precip_val, 1) if precip_val is not None else None,
        'Стан_поля': classify_state(ndvi_mean),
        'Дата_звіту': report_date_str
    })

df_report = pd.DataFrame(rows)
df_report.to_csv('report.csv', index=False, encoding='utf-8-sig')
print("Таблицю українською мовою збережено у report.csv")

# 6. Збереження готового ГІС-шару GeoPackage та стилю QML для QGIS
gdf_out = gdf[['Номер', 'Поле', 'geometry']].merge(df_report, on='Поле')
gdf_out.to_file('fields_monitoring.gpkg', layer='monitoring_ndvi', driver='GPKG')

qml_content = """<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.34.0" styleCategories="Symbology|Labeling">
  <renderer-v2 attr="NDVI_серед" type="graduatedSymbol" graduatedMethod="GraduatedColor" enableorderby="0">
    <ranges>
      <range render="true" lower="0.000" upper="0.120" symbol="0" label="0.00 - 0.12 (Відкритий ґрунт)"/>
      <range render="true" lower="0.120" upper="0.240" symbol="1" label="0.12 - 0.24 (Стерня / слабкі сходи)"/>
      <range render="true" lower="0.240" upper="0.400" symbol="2" label="0.24 - 0.40 (Озимі / трави)"/>
      <range render="true" lower="0.400" upper="1.000" symbol="3" label="&gt; 0.40 (Активна вегетація)"/>
    </ranges>
    <symbols>
      <symbol name="0" type="fill" alpha="0.85"><layer class="SimpleFill"><prop k="color" v="189,0,38,255"/><prop k="outline_color" v="35,35,35,255"/><prop k="outline_width" v="0.26"/></layer></symbol>
      <symbol name="1" type="fill" alpha="0.85"><layer class="SimpleFill"><prop k="color" v="253,141,60,255"/><prop k="outline_color" v="35,35,35,255"/><prop k="outline_width" v="0.26"/></layer></symbol>
      <symbol name="2" type="fill" alpha="0.85"><layer class="SimpleFill"><prop k="color" v="254,224,139,255"/><prop k="outline_color" v="35,35,35,255"/><prop k="outline_width" v="0.26"/></layer></symbol>
      <symbol name="3" type="fill" alpha="0.85"><layer class="SimpleFill"><prop k="color" v="26,152,80,255"/><prop k="outline_color" v="35,35,35,255"/><prop k="outline_width" v="0.26"/></layer></symbol>
    </symbols>
  </renderer-v2>
  <labeling type="simple">
    <settings calloutType="simple">
      <text-style fieldName="Поле || '\\n' || round(NDVI_серед, 2)" fontSize="8" fontFamily="Arial" isExpression="1" textColor="0,0,0,255">
        <text-buffer bufferDraw="1" bufferSize="0.8" bufferColor="255,255,255,255"/>
      </text-style>
    </settings>
  </labeling>
</qgis>"""

with open('fields_monitoring.qml', 'w', encoding='utf-8') as f_qml:
    f_qml.write(qml_content)
print("ГІС-пакет для QGIS збережено: fields_monitoring.gpkg та fields_monitoring.qml")

# 7. Побудова оглядової карти українською мовою без накладання підписів
fig, ax = plt.subplots(figsize=(13, 10))
gdf_out.plot(
    column='NDVI_серед',
    cmap='RdYlGn',
    vmin=0.0,
    vmax=0.75,
    legend=True,
    legend_kwds={'label': 'Середній вегетаційний індекс NDVI', 'shrink': 0.72},
    edgecolor='#222222',
    linewidth=0.7,
    ax=ax,
    missing_kwds={'color': 'lightgrey', 'label': 'Немає даних (хмари/сніг)'}
)

for idx, row in gdf_out.iterrows():
    pt = row.geometry.representative_point()
    ndvi_val = f"{row['NDVI_серед']:.2f}" if pd.notnull(row['NDVI_серед']) else "н/д"
    if row['Площа_га'] < 8.0:
        label_text = f"{row['Номер']}"
        f_size = 6.5
    else:
        label_text = f"{row['Поле']}\n({ndvi_val})"
        f_size = 7.5
    ax.annotate(
        label_text,
        xy=(pt.x, pt.y),
        ha='center',
        va='center',
        fontsize=f_size,
        fontweight='bold',
        color='#111111'
    )

ax.set_title(f"Супутниковий моніторинг полів (NDVI, вікно {window_days} діб до {report_date_str})", fontsize=14, fontweight='bold', pad=12)
ax.set_xlabel("Довгота (° сх. д.)", fontsize=10)
ax.set_ylabel("Широта (° пн. ш.)", fontsize=10)
ax.grid(True, linestyle='--', alpha=0.35)
plt.tight_layout()
plt.savefig('map_ndvi.png', dpi=300)
print("Оглядову карту збережено у map_ndvi.png. Успішно завершено!")