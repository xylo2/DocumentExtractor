# DocumentExtractor

[![CI](https://github.com/xylo2/DocumentExtractor/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/xylo2/DocumentExtractor/actions/workflows/ci.yml)

Librairie Python **100 % locale et hors-ligne** (GNU GPL v3) dédiée à
l'extraction de texte et de métadonnées depuis des pièces hétérogènes
(PDF natifs ou scannés OCR, Word, Excel, PowerPoint, OpenDocument, RTF,
agendas ICS, courriels `.eml`/`.mbox`/Outlook, SMS XML et messageries).

## Installation

```bash
pip install -e .
```

## Exemple d'utilisation

```python
from document_extractor import DocumentExtractor, ExtractorConfig

extractor = DocumentExtractor(ExtractorConfig(enable_ocr=True))
result = extractor.extract_file("exemple.docx")
for doc in result.documents:
    print(doc.period, doc.category, doc.suggested_filename)
```

## Contrats d'interface

Voir [docs/DOCUMENT_EXTRACTOR_INTERFACE.md](docs/DOCUMENT_EXTRACTOR_INTERFACE.md).
