#!/usr/bin/env python3
# Tre documenti di prova scritti da noi, senza LibreOffice: prova.odt, prova.docx e prova.html.   documenti.py CARTELLA
import os, sys, zipfile
d = sys.argv[1]; os.makedirs(d, exist_ok=True)
testo = "Prova di LibreOffice nel nostro Wine: documento scritto da HackMate-Live."
with zipfile.ZipFile(os.path.join(d, "prova.odt"), "w") as z:
    z.writestr(zipfile.ZipInfo("mimetype"), "application/vnd.oasis.opendocument.text")   # primo e senza compressione
    z.writestr("META-INF/manifest.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">'
        '<manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.text"/>'
        '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/></manifest:manifest>', zipfile.ZIP_DEFLATED)
    z.writestr("content.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" office:version="1.2"><office:body><office:text>'
        '<text:h text:outline-level="1">Prova ODT</text:h><text:p>' + testo + '</text:p></office:text></office:body></office:document-content>', zipfile.ZIP_DEFLATED)
with zipfile.ZipFile(os.path.join(d, "prova.docx"), "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
    z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    z.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        '<w:p><w:r><w:t>Prova DOCX</w:t></w:r></w:p><w:p><w:r><w:t>' + testo + '</w:t></w:r></w:p></w:body></w:document>')
with open(os.path.join(d, "prova.html"), "w", encoding="utf-8") as f:
    f.write('<!DOCTYPE html><html><head><meta charset="utf-8"><title>Prova</title></head><body><h1>Prova HTML</h1><p>' + testo + '</p></body></html>')
with open(os.path.join(d, "prova.csv"), "w", encoding="utf-8") as f:
    f.write("nome,numero\nuno,1\ndue,2\ntre,3\n")
print("documenti in", d)
