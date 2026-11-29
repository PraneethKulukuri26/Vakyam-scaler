"""Composition root and dependency injection providers for FastAPI."""

from threading import RLock
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, Request

from voice_engine.adapters.outbound.llm.gemini import GeminiStructuredLLMClient
from voice_engine.adapters.outbound.stt.sarvam import SarvamClient, SarvamProvider
from voice_engine.application.audio.ports import AudioStorageReader
from voice_engine.application.audio.service import AudioIngestionService
from voice_engine.application.auth.service import AuthService
from voice_engine.application.forms.service import FormService
from voice_engine.application.forms.templates import TemplateCatalog, TemplateImportService
from voice_engine.application.intelligence.service import LLMIntegrationService
from voice_engine.application.khata.service import KhataService
from voice_engine.application.lists.service import ListService
from voice_engine.application.pins.service import PinService
from voice_engine.application.processing.service import ProcessingService
from voice_engine.application.recordings.service import RecordingService
from voice_engine.application.transcription.service import TranscriptionService
from voice_engine.core.config import Settings, get_settings
from voice_engine.domain.transcription.exceptions import ProviderConfigurationError
from voice_engine.domain.transcription.ports import STTProvider
from voice_engine.infrastructure.audio.chunker import SilenceAwareAudioChunker
from voice_engine.infrastructure.audio.format_detector import MagicByteFormatDetector
from voice_engine.infrastructure.audio.metadata_extractor import MutagenMetadataExtractor
from voice_engine.infrastructure.audio.temporary_storage import LocalTemporaryAudioStorage
from voice_engine.infrastructure.audio.validator import AudioPolicyValidator
from voice_engine.infrastructure.forms.xlsform import OpenpyxlXLSFormConverter
from voice_engine.infrastructure.persistence.sqlite_auth_repository import SQLiteAuthRepository
from voice_engine.infrastructure.persistence.sqlite_bootstrap import initialize_sqlite_database
from voice_engine.infrastructure.persistence.sqlite_form_repository import SQLiteFormRepository
from voice_engine.infrastructure.persistence.sqlite_form_template_repository import (
    SQLiteFormTemplateRepository,
)
from voice_engine.infrastructure.persistence.sqlite_khata_repository import SQLiteKhataRepository
from voice_engine.infrastructure.persistence.sqlite_list_repository import SQLiteListRepository
from voice_engine.infrastructure.persistence.sqlite_pin_repository import SQLitePinRepository
from voice_engine.infrastructure.persistence.sqlite_processing_repository import (
    SQLiteProcessingRepository,
    SQLiteProcessingUnitOfWork,
)
from voice_engine.infrastructure.persistence.sqlite_recording_repository import (
    SQLiteRecordingRepository,
)
from voice_engine.infrastructure.recordings.audio_inspector import LocalRecordingAudioInspector
from voice_engine.infrastructure.recordings.local_storage import LocalDurableRecordingStorage
from voice_engine.use_cases import UseCaseRegistry
from voice_engine.use_cases.create_list import (
    CreateListUseCaseHandler,
    IntelligenceCreateListProcessor,
)
from voice_engine.use_cases.credit_book.interpreter import LLMKhataInterpreter
from voice_engine.use_cases.fill_form.document_reader import (
    LLMDocumentFormReader,
    LLMFormDesigner,
)
from voice_engine.use_cases.fill_form.processor import LLMFormFiller
from voice_engine.use_cases.fill_form.templates import builtin_templates
from voice_engine.use_cases.llm_exceptions import LLMConfigurationError
from voice_engine.use_cases.llm_ports import StructuredLLMClient


def get_app_settings(request: Request) -> Settings:
    """Provide application settings wired at app creation, falling back to cached defaults."""
    app_settings: Settings | None = getattr(request.app.state, "settings", None)
    return app_settings if app_settings is not None else get_settings()


def build_audio_storage(settings: Settings) -> LocalTemporaryAudioStorage:
    """Construct temporary audio storage configured from settings."""
    return LocalTemporaryAudioStorage(base_directory=settings.audio_temp_directory)


def build_audio_ingestion_service(
    settings: Settings,
    *,
    storage: LocalTemporaryAudioStorage | None = None,
) -> AudioIngestionService:
    """Assemble the Phase 2 audio ingestion service from configured adapters."""
    active_storage = storage or build_audio_storage(settings)
    validator = AudioPolicyValidator(
        allowed_formats=settings.audio_allowed_formats,
        max_file_size_bytes=settings.audio_max_file_size_bytes,
        max_duration_ms=settings.audio_max_duration_ms,
    )
    format_detector = MagicByteFormatDetector()
    metadata_extractor = MutagenMetadataExtractor()
    return AudioIngestionService(
        storage=active_storage,
        validator=validator,
        format_detector=format_detector,
        metadata_extractor=metadata_extractor,
        max_file_size_bytes=settings.audio_max_file_size_bytes,
    )


def build_stt_provider(
    settings: Settings,
    *,
    storage_reader: AudioStorageReader | None = None,
) -> STTProvider:
    """Select and construct the configured STTProvider adapter centrally."""
    selected = settings.stt_provider.strip().lower()
    reader = storage_reader or build_audio_storage(settings)

    if selected == "sarvam":
        api_key = settings.sarvam_api_key.get_secret_value() if settings.sarvam_api_key else None
        client = SarvamClient(
            api_key=api_key,
            base_url=settings.sarvam_base_url,
            model=settings.sarvam_model,
            timeout_seconds=settings.stt_request_timeout_seconds,
        )
        return SarvamProvider(client=client, storage_reader=reader)

    raise ProviderConfigurationError(
        f"Unsupported STT provider '{settings.stt_provider}'. No fallback is allowed."
    )


def build_transcription_service(
    settings: Settings,
    *,
    audio_ingestion: AudioIngestionService | None = None,
    provider: STTProvider | None = None,
) -> TranscriptionService:
    """Assemble the reusable Phase 4 TranscriptionService from configured dependencies."""
    storage = build_audio_storage(settings)
    ingestion = audio_ingestion or build_audio_ingestion_service(settings, storage=storage)
    active_provider = provider or build_stt_provider(settings, storage_reader=storage)
    chunker = (
        SilenceAwareAudioChunker(storage=storage) if settings.long_audio_chunking_enabled else None
    )
    return TranscriptionService(
        audio_ingestion=ingestion,
        provider=active_provider,
        chunker=chunker,
        max_total_duration_ms=settings.audio_max_duration_ms,
        chunk_concurrency=settings.stt_chunk_concurrency,
    )


def get_audio_ingestion_service(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> AudioIngestionService:
    """Return reusable AudioIngestionService from app state or build from settings."""
    cached: AudioIngestionService | None = getattr(
        request.app.state, "audio_ingestion_service", None
    )
    return cached if cached is not None else build_audio_ingestion_service(settings)


def get_stt_provider(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> STTProvider:
    """Return reusable STTProvider from app state or build from settings."""
    cached: STTProvider | None = getattr(request.app.state, "stt_provider", None)
    return cached if cached is not None else build_stt_provider(settings)


def get_transcription_service(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> TranscriptionService:
    """Return reusable TranscriptionService from app state or build from settings."""
    cached: TranscriptionService | None = getattr(request.app.state, "transcription_service", None)
    return cached if cached is not None else build_transcription_service(settings)


def build_auth_service(
    settings: Settings,
    *,
    initialize_schema: bool = True,
) -> AuthService:
    """Initialize SQLite auth repository and construct AuthService."""
    repo = SQLiteAuthRepository(db_path=settings.sqlite_db_path)
    if initialize_schema:
        repo.initialize()
    return AuthService(
        repository=repo,
        session_ttl_hours=settings.auth_session_ttl_hours,
    )


def get_auth_service(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> AuthService:
    """Return reusable AuthService from app state or build from settings."""
    cached: AuthService | None = getattr(request.app.state, "auth_service", None)
    return cached if cached is not None else build_auth_service(settings)


def build_gemini_llm_client(settings: Settings) -> GeminiStructuredLLMClient | None:
    """Construct Gemini outbound client if GEMINI_API_KEY is configured, else None."""
    selected = settings.llm_provider.strip().lower()
    if selected != "gemini":
        raise LLMConfigurationError(f"Unsupported LLM provider '{settings.llm_provider}'.")
    api_key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None
    if not api_key or not api_key.strip():
        return None
    return GeminiStructuredLLMClient(api_key=api_key, model=settings.gemini_model)


def build_llm_integration_service(
    settings: Settings,
    *,
    provider: StructuredLLMClient | None = None,
) -> LLMIntegrationService:
    """Construct reusable provider-independent LLMIntegrationService."""
    active_provider = provider if provider is not None else build_gemini_llm_client(settings)
    return LLMIntegrationService(
        provider=active_provider,
        default_timeout_seconds=settings.effective_llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
        retry_base_delay_seconds=settings.llm_retry_base_delay_seconds,
    )


def get_llm_integration_service(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> LLMIntegrationService:
    """Return reusable LLMIntegrationService from app state or build from settings."""
    cached: LLMIntegrationService | None = getattr(request.app.state, "llm_service", None)
    return cached if cached is not None else build_llm_integration_service(settings)


def build_use_case_registry(
    settings: Settings | None = None,
    *,
    llm_service: LLMIntegrationService | None = None,
) -> UseCaseRegistry:
    """Construct UseCaseRegistry wiring intelligence processor only when LLM is configured."""
    registry = UseCaseRegistry()
    active_llm = llm_service
    if active_llm is None and settings is not None:
        active_llm = build_llm_integration_service(settings)
    if active_llm is not None and active_llm.is_configured:
        processor = IntelligenceCreateListProcessor(llm_service=active_llm)
        registry.register(CreateListUseCaseHandler(processor=processor))
    else:
        registry.register(CreateListUseCaseHandler())
    return registry


def get_use_case_registry(request: Request) -> UseCaseRegistry:
    """Return singleton UseCaseRegistry from app state or build fresh instance."""
    cached: UseCaseRegistry | None = getattr(request.app.state, "use_case_registry", None)
    return cached if cached is not None else build_use_case_registry()


def build_list_service(
    settings: Settings,
    *,
    sqlite_lock: "RLock | None" = None,
    initialize_schema: bool = True,
) -> ListService:
    """Apply additive list schema migrations and construct ListService."""
    repo = SQLiteListRepository(db_path=settings.sqlite_db_path, lock=sqlite_lock)
    if initialize_schema:
        repo.initialize()
    return ListService(repository=repo)


def get_list_service(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ListService:
    """Return reusable ListService from app state or build from settings."""
    cached: ListService | None = getattr(request.app.state, "list_service", None)
    return cached if cached is not None else build_list_service(settings)


def build_recording_storage(settings: Settings) -> LocalDurableRecordingStorage:
    """Construct configured durable recording blob storage."""
    if settings.recording_storage_backend != "local":
        raise ProviderConfigurationError(
            f"Unsupported recording storage backend '{settings.recording_storage_backend}'."
        )
    return LocalDurableRecordingStorage(base_directory=settings.recording_storage_directory)


def build_recording_service(
    settings: Settings,
    *,
    transcription_service: TranscriptionService | None = None,
    recording_storage: LocalDurableRecordingStorage | None = None,
    worker_instance_id: str | None = None,
    sqlite_lock: "RLock | None" = None,
    initialize_schema: bool = True,
) -> RecordingService:
    """Apply Migration 002 and construct RecordingService connected to Voice Engine."""
    repo = SQLiteRecordingRepository(db_path=settings.sqlite_db_path, lock=sqlite_lock)
    if initialize_schema:
        repo.initialize()
    storage = recording_storage or build_recording_storage(settings)
    validator = AudioPolicyValidator(
        allowed_formats=settings.audio_allowed_formats,
        max_file_size_bytes=settings.audio_max_file_size_bytes,
        max_duration_ms=settings.audio_max_duration_ms,
    )
    inspector = LocalRecordingAudioInspector(
        storage=storage,
        validator=validator,
        format_detector=MagicByteFormatDetector(),
        metadata_extractor=MutagenMetadataExtractor(),
    )
    active_transcription = transcription_service or build_transcription_service(settings)
    return RecordingService(
        repository=repo,
        storage=storage,
        inspector=inspector,
        transcription_service=active_transcription,
        max_file_size_bytes=settings.audio_max_file_size_bytes,
        http_request_timeout_seconds=settings.http_request_timeout_seconds,
        upload_timeout_seconds=settings.upload_timeout_seconds,
        worker_instance_id=worker_instance_id or f"wrk_{uuid4().hex[:16]}",
    )


def get_recording_service(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RecordingService:
    """Return reusable RecordingService from app state or build from settings."""
    cached: RecordingService | None = getattr(request.app.state, "recording_service", None)
    if cached is not None:
        return cached
    transcription: TranscriptionService | None = getattr(
        request.app.state, "transcription_service", None
    )
    return build_recording_service(settings, transcription_service=transcription)


def build_processing_service(
    settings: Settings,
    *,
    recording_service: RecordingService | None = None,
    list_service: ListService | None = None,
    use_case_registry: UseCaseRegistry | None = None,
    worker_instance_id: str | None = None,
    sqlite_lock: "RLock | None" = None,
    initialize_schema: bool = True,
) -> ProcessingService:
    """Construct ProcessingService backed by atomic SQLite Unit of Work & UseCaseRegistry."""
    shared_lock = sqlite_lock or RLock()
    if initialize_schema:
        initialize_sqlite_database(settings.sqlite_db_path, lock=shared_lock)
    auth_repo = SQLiteAuthRepository(db_path=settings.sqlite_db_path)
    list_repo = SQLiteListRepository(db_path=settings.sqlite_db_path, lock=shared_lock)
    proc_repo = SQLiteProcessingRepository(db_path=settings.sqlite_db_path, lock=shared_lock)
    uow = SQLiteProcessingUnitOfWork(
        db_path=settings.sqlite_db_path,
        list_repo=list_repo,
        lock=shared_lock,
    )
    active_worker_id = worker_instance_id or f"wrk_{uuid4().hex[:16]}"
    active_rec = recording_service or build_recording_service(
        settings,
        worker_instance_id=active_worker_id,
        sqlite_lock=shared_lock,
        initialize_schema=False,
    )
    active_lists = list_service or ListService(repository=list_repo)
    active_registry = use_case_registry or build_use_case_registry()
    return ProcessingService(
        processing_repo=proc_repo,
        commit_uow=uow,
        recording_service=active_rec,
        list_service=active_lists,
        auth_repository=auth_repo,
        use_case_registry=active_registry,
        worker_instance_id=active_worker_id,
        processing_timeout_seconds=settings.effective_processing_timeout_seconds,
        clarification_ttl_seconds=settings.processing_clarification_ttl_seconds,
        max_clarification_rounds=settings.processing_max_clarification_rounds,
        default_list_title=settings.processing_default_list_title,
    )


def get_processing_service(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ProcessingService:
    """Return reusable ProcessingService from app state or build from settings."""
    cached: ProcessingService | None = getattr(request.app.state, "processing_service", None)
    if cached is not None:
        return cached
    return build_processing_service(
        settings,
        recording_service=getattr(request.app.state, "recording_service", None),
        list_service=getattr(request.app.state, "list_service", None),
        use_case_registry=getattr(request.app.state, "use_case_registry", None),
        worker_instance_id=getattr(request.app.state, "worker_instance_id", None),
    )


def build_form_service(
    settings: Settings,
    *,
    recording_service: RecordingService | None = None,
    llm_service: LLMIntegrationService | None = None,
    sqlite_lock: "RLock | None" = None,
) -> FormService:
    """Construct the voice form-filling service (repository, AI filler, templates)."""
    active_llm = llm_service if llm_service is not None else build_llm_integration_service(settings)
    return FormService(
        repository=SQLiteFormRepository(db_path=settings.sqlite_db_path, lock=sqlite_lock),
        auth_repository=SQLiteAuthRepository(db_path=settings.sqlite_db_path),
        recording_service=recording_service or build_recording_service(settings),
        filler=LLMFormFiller(llm_service=active_llm if active_llm.is_configured else None),
        catalog=TemplateCatalog(
            builtin=builtin_templates,
            repository=SQLiteFormTemplateRepository(
                db_path=settings.sqlite_db_path, lock=sqlite_lock
            ),
        ),
        fill_timeout_seconds=settings.effective_processing_timeout_seconds,
    )


def get_form_service(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> FormService:
    """Return reusable FormService from app state or build from settings."""
    cached: FormService | None = getattr(request.app.state, "form_service", None)
    if cached is not None:
        return cached
    return build_form_service(
        settings,
        recording_service=getattr(request.app.state, "recording_service", None),
        llm_service=getattr(request.app.state, "llm_service", None),
    )


def build_template_import_service(
    settings: Settings,
    *,
    sqlite_lock: "RLock | None" = None,
    provider: StructuredLLMClient | None = None,
) -> TemplateImportService:
    """Construct photo/PDF and XLSForm template import with a longer, vision-friendly LLM budget."""
    active_provider = provider if provider is not None else build_gemini_llm_client(settings)
    document_llm = LLMIntegrationService(
        provider=active_provider,
        default_timeout_seconds=55.0,
        max_retries=1,
        retry_base_delay_seconds=settings.llm_retry_base_delay_seconds,
    )
    return TemplateImportService(
        repository=SQLiteFormTemplateRepository(db_path=settings.sqlite_db_path, lock=sqlite_lock),
        auth_repository=SQLiteAuthRepository(db_path=settings.sqlite_db_path),
        reader=LLMDocumentFormReader(
            llm_service=document_llm if document_llm.is_configured else None
        ),
        xlsform=OpenpyxlXLSFormConverter(),
        designer=LLMFormDesigner(llm_service=document_llm if document_llm.is_configured else None),
        read_timeout_seconds=60.0,
    )


def get_template_import_service(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> TemplateImportService:
    """Return reusable TemplateImportService from app state or build from settings."""
    cached: TemplateImportService | None = getattr(
        request.app.state, "template_import_service", None
    )
    return cached if cached is not None else build_template_import_service(settings)


def build_pin_service(settings: Settings, *, sqlite_lock: "RLock | None" = None) -> PinService:
    """Construct the workspace pin service."""
    return PinService(
        repository=SQLitePinRepository(db_path=settings.sqlite_db_path, lock=sqlite_lock),
        auth_repository=SQLiteAuthRepository(db_path=settings.sqlite_db_path),
    )


def get_pin_service(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> PinService:
    """Return reusable PinService from app state or build from settings."""
    cached: PinService | None = getattr(request.app.state, "pin_service", None)
    return cached if cached is not None else build_pin_service(settings)


def build_khata_service(
    settings: Settings,
    *,
    recording_service: RecordingService | None = None,
    llm_service: LLMIntegrationService | None = None,
    sqlite_lock: "RLock | None" = None,
) -> KhataService:
    """Construct the voice credit book service."""
    active_llm = llm_service if llm_service is not None else build_llm_integration_service(settings)
    return KhataService(
        repository=SQLiteKhataRepository(db_path=settings.sqlite_db_path, lock=sqlite_lock),
        auth_repository=SQLiteAuthRepository(db_path=settings.sqlite_db_path),
        recording_service=recording_service or build_recording_service(settings),
        interpreter=LLMKhataInterpreter(
            llm_service=active_llm if active_llm.is_configured else None
        ),
        timeout_seconds=settings.effective_processing_timeout_seconds,
    )


def get_khata_service(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> KhataService:
    """Return reusable KhataService from app state or build from settings."""
    cached: KhataService | None = getattr(request.app.state, "khata_service", None)
    if cached is not None:
        return cached
    return build_khata_service(
        settings,
        recording_service=getattr(request.app.state, "recording_service", None),
        llm_service=getattr(request.app.state, "llm_service", None),
    )


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
AudioIngestionServiceDep = Annotated[AudioIngestionService, Depends(get_audio_ingestion_service)]
STTProviderDep = Annotated[STTProvider, Depends(get_stt_provider)]
TranscriptionServiceDep = Annotated[TranscriptionService, Depends(get_transcription_service)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
UseCaseRegistryDep = Annotated[UseCaseRegistry, Depends(get_use_case_registry)]
LLMIntegrationServiceDep = Annotated[LLMIntegrationService, Depends(get_llm_integration_service)]
ListServiceDep = Annotated[ListService, Depends(get_list_service)]
RecordingServiceDep = Annotated[RecordingService, Depends(get_recording_service)]
ProcessingServiceDep = Annotated[ProcessingService, Depends(get_processing_service)]
FormServiceDep = Annotated[FormService, Depends(get_form_service)]
PinServiceDep = Annotated[PinService, Depends(get_pin_service)]
KhataServiceDep = Annotated[KhataService, Depends(get_khata_service)]
TemplateImportServiceDep = Annotated[TemplateImportService, Depends(get_template_import_service)]
