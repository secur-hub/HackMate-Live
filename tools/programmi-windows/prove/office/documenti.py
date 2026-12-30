"""documenti.py CARTELLA: un .docx, un .xlsx e un .pptx piccolissimi, scritti da noi secondo lo standard ECMA-376."""
import sys
import zipfile
TESTA = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
P = "http://schemas.openxmlformats.org/package/2006/"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
M = "http://schemas.openxmlformats.org/presentationml/2006/main"
FRASE = "Prova di HackMate documento nostro"


def legami(*voci):
    return TESTA + f'<Relationships xmlns="{P}relationships">' + "".join(
        f'<Relationship Id="rId{i}" Type="{R}/{tipo}" Target="{dove}"/>' for i, (tipo, dove) in enumerate(voci, 1)) + "</Relationships>"


def scrivi(nome, principale, parti):
    base = "application/vnd.openxmlformats-officedocument."
    tipi = TESTA + f'<Types xmlns="{P}content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' + "".join(
        f'<Override PartName="/{p}" ContentType="{base}{t}+xml"/>' for p, (t, _) in parti.items() if t) + "</Types>"
    with zipfile.ZipFile(nome, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", tipi)
        z.writestr("_rels/.rels", legami(("officeDocument", principale)))
        for p, (_, t) in parti.items():
            z.writestr(p, t)


qui = sys.argv[1]
scrivi(f"{qui}/Prova di Word.docx", "word/document.xml", {"word/document.xml": ("wordprocessingml.document.main",
       TESTA + f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>{FRASE}</w:t></w:r></w:p></w:body></w:document>')})
scrivi(f"{qui}/Prova di Excel.xlsx", "xl/workbook.xml", {
    "xl/workbook.xml": ("spreadsheetml.sheet.main", TESTA + f'<workbook xmlns="{S}" xmlns:r="{R}"><sheets><sheet name="Prova" sheetId="1" r:id="rId1"/></sheets></workbook>'),
    "xl/_rels/workbook.xml.rels": ("", legami(("worksheet", "worksheets/sheet1.xml"))),
    "xl/worksheets/sheet1.xml": ("spreadsheetml.worksheet", TESTA + f'<worksheet xmlns="{S}"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>{FRASE}</t></is></c><c r="B1"><v>42</v></c></row></sheetData></worksheet>')})
GRUPPO = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
NS = f'xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{M}"'
SCRITTA = ('<p:sp><p:nvSpPr><p:cNvPr id="2" name="Testo"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="900000" y="900000"/><a:ext cx="8000000" cy="900000"/></a:xfrm>'
           f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr/><a:p><a:r><a:rPr lang="it-IT" sz="3200"/><a:t>{FRASE}</a:t></a:r></a:p></p:txBody></p:sp>')
TINTE = "".join(f"<a:{n}><a:srgbClr val=\"{v}\"/></a:{n}>" for n, v in [("dk1", "000000"), ("lt1", "FFFFFF"), ("dk2", "333333"), ("lt2", "EEEEEE"), ("accent1", "2060A0"), ("accent2", "A06020"),
                ("accent3", "20A060"), ("accent4", "A02060"), ("accent5", "6020A0"), ("accent6", "60A020"), ("hlink", "0000FF"), ("folHlink", "800080")])
PIENO, RIGA = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>', '<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
CAR = '<a:latin typeface="Arial"/><a:ea typeface=""/><a:cs typeface=""/>'
TEMA = (f'<a:theme xmlns:a="{A}" name="Prova"><a:themeElements><a:clrScheme name="Prova">{TINTE}</a:clrScheme><a:fontScheme name="Prova"><a:majorFont>{CAR}</a:majorFont><a:minorFont>{CAR}</a:minorFont></a:fontScheme>'
        f'<a:fmtScheme name="Prova"><a:fillStyleLst>{PIENO * 3}</a:fillStyleLst><a:lnStyleLst>{RIGA * 3}</a:lnStyleLst><a:effectStyleLst>{"<a:effectStyle><a:effectLst/></a:effectStyle>" * 3}</a:effectStyleLst>'
        f'<a:bgFillStyleLst>{PIENO * 3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')
MAPPA = '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
scrivi(f"{qui}/Prova di PowerPoint.pptx", "ppt/presentation.xml", {
    "ppt/presentation.xml": ("presentationml.presentation.main", TESTA + f'<p:presentation {NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst><p:sldId id="256" r:id="rId2"/></p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>'),
    "ppt/_rels/presentation.xml.rels": ("", legami(("slideMaster", "slideMasters/slideMaster1.xml"), ("slide", "slides/slide1.xml"))),
    "ppt/slideMasters/slideMaster1.xml": ("presentationml.slideMaster", TESTA + f'<p:sldMaster {NS}><p:cSld><p:spTree>{GRUPPO}</p:spTree></p:cSld>{MAPPA}<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>'),
    "ppt/slideMasters/_rels/slideMaster1.xml.rels": ("", legami(("slideLayout", "../slideLayouts/slideLayout1.xml"), ("theme", "../theme/theme1.xml"))),
    "ppt/slideLayouts/slideLayout1.xml": ("presentationml.slideLayout", TESTA + f'<p:sldLayout {NS} type="blank"><p:cSld name="Vuota"><p:spTree>{GRUPPO}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'),
    "ppt/slideLayouts/_rels/slideLayout1.xml.rels": ("", legami(("slideMaster", "../slideMasters/slideMaster1.xml"))),
    "ppt/slides/slide1.xml": ("presentationml.slide", TESTA + f'<p:sld {NS}><p:cSld><p:spTree>{GRUPPO}{SCRITTA}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'),
    "ppt/slides/_rels/slide1.xml.rels": ("", legami(("slideLayout", "../slideLayouts/slideLayout1.xml"))),
    "ppt/theme/theme1.xml": ("theme", TESTA + TEMA)})
