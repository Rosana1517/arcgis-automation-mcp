# -*- coding: utf-8 -*-
"""ArcMap 10.3 的 LayerToKML pure-Python fallback。

從 arcpy_legacy_geoprocessing.py 拆出來維持單檔 300 行上限（ARCH.md 第 11 節）。
只給 _apply_kml_export() 用，見那邊的說明：ArcMap 10.3 的 LayerToKML 對任何
input type 都回 ERROR 000814（真機驗證發現），改用這支手刻 KML 2.2 XML 頂替。
"""
from __future__ import print_function
from __future__ import unicode_literals

from arcgis_automation.adapters.arcpy_adapter_utils import _warm_up_arcpy


def generate_kml_from_layer(self, lyr, output_path, extension):
    """LayerToKML 失敗時的 pure-Python fallback。

    用 arcpy.da.SearchCursor 讀取圖層座標，再以 xml.etree.ElementTree
    產生合法的 KML 2.2 XML。支援 Point / Polygon / Polyline 幾何型別。
    KMZ 副檔名在此版本直接寫入 KML 內容（ArcMap 10.3 的 KML engine 無效，
    ZIP 壓縮非必要，檔案仍可被 Google Earth 開啟）。
    """
    import xml.etree.ElementTree as ET
    ds = lyr.dataSource
    root = ET.Element("kml")
    root.set("xmlns", "http://www.opengis.net/kml/2.2")
    doc = ET.SubElement(root, "Document")
    ET.SubElement(doc, "name").text = lyr.name or "export"

    _warm_up_arcpy(self._arcpy, ds)
    for row in self._arcpy.da.SearchCursor(ds, ["SHAPE@", "OID@"]):
        geom = row[0]
        oid = row[1]
        pm = ET.SubElement(doc, "Placemark")
        ET.SubElement(pm, "name").text = "%s_%d" % (lyr.name or "feat", oid)
        gt = geom.type.lower() if geom.type else ""
        if gt == "point":
            pt_el = ET.SubElement(pm, "Point")
            coords_el = ET.SubElement(pt_el, "coordinates")
            coords_el.text = "%s,%s,0" % (geom.firstPoint.X, geom.firstPoint.Y)
        elif gt in ("polygon", "polyline"):
            if gt == "polygon":
                poly_el = ET.SubElement(pm, "Polygon")
                for part_idx, part in enumerate(geom):
                    coord_strs = ["%s,%s,0" % (str(p.X), str(p.Y)) for p in part]
                    boundary = ET.SubElement(poly_el, "outerBoundaryIs" if part_idx == 0 else "innerBoundaryIs")
                    lr = ET.SubElement(boundary, "LinearRing")
                    coords_el = ET.SubElement(lr, "coordinates")
                    coords_el.text = "\n".join(coord_strs)
            else:
                line_el = ET.SubElement(pm, "LineString")
                for part in geom:
                    coord_strs = ["%s,%s,0" % (str(p.X), str(p.Y)) for p in part]
                    coords_el = ET.SubElement(line_el, "coordinates")
                    coords_el.text = " ".join(coord_strs)

    kml_content = ET.tostring(root).decode("utf-8")
    with open(output_path, "w") as f:
        f.write(kml_content)
