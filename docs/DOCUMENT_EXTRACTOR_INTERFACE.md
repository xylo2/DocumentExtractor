# Contrats d'interface `DocumentExtractor`

Document de référence pour garantir le respect exact des signatures,
paramètres et structures retournées vers l'application appelante.

## 1. Point d'entrée public (`document_extractor`)
- `__version__: str` : version courante du paquet (ex. `"0.1.0"`).
- `SUPPORTED_EXTENSIONS: FrozenSet[str]` : ensemble des extensions
  prises en charge (`.pdf`, `.docx`, `.odt`, `.rtf`, `.xlsx`, `.xls`,
  `.pptx`, `.html`, `.htm`, `.txt`, `.md`, `.csv`, `.log`, `.ics`,
  `.xml`, `.eml`, `.mbox`, `.msg`, `.pst`, `.ost`, `.json`, `.vtt`
  et médias délégués à `AudioTranscriber`).
- `is_supported_file(file_path: str) -> bool` : indique si le fichier
  est extractible par la librairie.

## 2. Configuration (`document_extractor.config.ExtractorConfig`)
Dataclass regroupant les options d'extraction :
- `enable_ocr: bool = True` : active RapidOCR sur images et PDF scannés.
- `enable_audio: bool = True` : délègue les audios/vidéos/aup3 à
  `AudioTranscriber` si installé.
- `enable_diarization: bool = True` : active la distinction des
  interlocuteurs (`Interlocuteur_1`, `Interlocuteur_2`...).
- `whisper_model: str = "base"` : taille du modèle Whisper.
- `ignore_google_chat_images: bool = True` : ignore les images jointes
  dans les dossiers Google Chat Takeout.
- `cache_dir: str = ""` : répertoire optionnel pour le cache disque
  d'indexation SMS/Chats (vide = cache désactivé).
- `main_character_token: str = "{MAIN_CHARACTER}"` : jeton inséré dans
  les en-têtes SMS/Audio pour représenter l'utilisateur principal.

## 3. Modèles de sortie (`document_extractor.models`)
- `ExtractedDocument(period: str, category: str, suggested_filename: str, content: str, source_path: str)` :
  - `period` : période normalisée `"AAAA-MM"` ou `"Date_Inconnue"`.
  - `category` : `"PDF"`, `"Documents"`, `"Images"`, `"Agendas"`,
    `"SMS"`, `"Emails"`, `"Chats"`, `"Audio"` ou `"Videos"`.
- `ExtractionBatchResult` :
  - `documents: List[ExtractedDocument]` : pièces extraites prêtes à écrire.
  - `discovered_phones: Set[str]` : numéros canoniques détectés.
  - `discovered_emails: Set[str]` : adresses e-mail détectées.
  - `warnings: List[str]` : anomalies non bloquantes rencontrées.

## 4. Façade principale (`document_extractor.engine.DocumentExtractor`)
- `DocumentExtractor(config: Optional[ExtractorConfig] = None, stop_event: Optional[threading.Event] = None)` :
  instancie les extracteurs spécialisés en chargement paresseux.
- `extract_file(file_path: str, allowed_phones: Optional[Dict[str, str]] = None, allowed_emails: Optional[Set[str]] = None, allowed_chat_names: Optional[Set[str]] = None, allowed_chat_titles: Optional[Set[str]] = None, allowed_email_subjects: Optional[Set[str]] = None) -> ExtractionBatchResult` :
  - Extrait le fichier source en lecture seule, applique les filtres
    optionnels (contacts SMS, e-mails, conversations, objets e-mails)
    et retourne un `ExtractionBatchResult`.
  - Lève `FileNotFoundError` si `file_path` est introuvable.
- `inspect_chat_file(file_path: str) -> Optional[Dict[str, Any]]` :
  retourne `{"platform": str, "title": str, "participants": List[str], "count": int}`
  si `file_path` est un export de messagerie reconnu, sinon `None`.
- `inspect_email_archive(file_path: str) -> Optional[Dict[str, Any]]` :
  analyse les en-têtes d'un `.eml`, `.mbox`, `.msg`, `.pst` ou `.ost`
  sans décoder les corps ni pièces jointes et retourne
  `{"platform": "Email", "contacts": {email: display_name}, "threads": [...], "total_messages": int}`.
- `inspect_sms_xml(xml_path: str) -> Dict[str, Dict[str, Any]]` :
  analyse un export SMS Backup & Restore (`.xml`) et retourne les
  statistiques par numéro `{phone: {"phone": str, "name": str, "count": int}}`.
- `is_contact_catalog(file_path: str) -> bool` : détecte si un `.csv`
  ou `.vcf` est un carnet de contacts (afin de ne pas l'extraire comme
  un document texte brut).

## 5. Inspection et purge de métadonnées (`document_extractor.MetadataCleaner`)
- `MetadataCleaner.inspect_file(file_path: str) -> Dict[str, Any]` :
  détecte les métadonnées cachées (EXIF/GPS sur images, propriétés/révisions
  sur `.docx`, métadonnées internes sur `.pdf`) et retourne `{"path": str, "findings": List[str]}`.
- `MetadataCleaner.clean_file(src_path: str, dest_path: str) -> bool` :
  copie `src_path` vers `dest_path` en purgeant les métadonnées cachées (`True` si nettoyé).
- `MetadataCleaner.scan_directory(sources_dir: str, extra_files: Optional[Iterable[str]] = None) -> List[Dict[str, Any]]`
  et `clean_directory_copies(sources_dir: str, out_dir: str, extra_files: Optional[Iterable[str]] = None) -> Tuple[int, int, str]`.
