<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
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
      <text-style fieldName="Поле || '
' || round(NDVI_серед, 2)" fontSize="8" fontFamily="Arial" isExpression="1" textColor="0,0,0,255">
        <text-buffer bufferDraw="1" bufferSize="0.8" bufferColor="255,255,255,255"/>
      </text-style>
    </settings>
  </labeling>
</qgis>