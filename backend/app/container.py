"""The only place that knows which concrete parts the app is made of."""

from collections.abc import Callable
from dataclasses import dataclass

from fastapi import APIRouter

from app.adapters.audio.folder import FolderProvider
from app.adapters.audio.length import length
from app.adapters.audio.parquet import ParquetProvider
from app.adapters.audio.peaks import FfmpegPeaks, playable
from app.adapters.audio.tar import TarProvider
from app.adapters.database import (
    AudioSourceRepo,
    Database,
    ImageProjectRepo,
    ReviewRepo,
    SuggestionRepo,
)
from app.adapters.drives import google_drives
from app.adapters.images.exporters import CocoExporter, YoloExporter
from app.adapters.images.folder_store import FolderImageStore
from app.api import audio, files, images, live, suggestions, transfer
from app.config import Config
from app.services.audio import AudioService
from app.services.audio_checks import check_audio
from app.services.files import FileBrowser
from app.services.fill import FillService
from app.services.images import ImageService
from app.services.live import LiveService
from app.services.suggestions import BoxSuggestions, SuggestionService, TranscriptSuggestions
from app.services.transfer import TransferService


@dataclass
class Parts:
    routers: list[APIRouter]
    close: Callable[[], None]


def build(config: Config) -> Parts:
    for name in ("ses", "gorsel"):
        (config.drop / name).mkdir(parents=True, exist_ok=True)
    db = Database(config.data / "atolye.db")

    audio_service = AudioService(
        AudioSourceRepo(db),
        ReviewRepo(db),
        # A new audio format is one more provider here.
        [FolderProvider(), ParquetProvider(), TarProvider()],
        FfmpegPeaks(),
        playable,
        config.data / "cache",
    )
    # A new export format is one more exporter here.
    image_service = ImageService(ImageProjectRepo(db), FolderImageStore, [YoloExporter(), CocoExporter()])
    suggestion_service = SuggestionService(
        SuggestionRepo(db),
        {"transcript": TranscriptSuggestions(audio_service), "boxes": BoxSuggestions(image_service)},
    )

    def check_source(id: str) -> list[dict]:
        records, dataset = audio_service.current(id)
        return check_audio(records, length, dataset.audio if dataset.instant else None)

    inbox = {area: config.drop / area for area in ("ses", "gorsel")}
    browser = FileBrowser(list(inbox.values()), google_drives)
    return Parts(
        routers=[
            files.build_router(browser),
            audio.build_router(audio_service, check_source),
            images.build_router(image_service, FillService(image_service)),
            suggestions.build_router(suggestion_service),
            live.build_router(LiveService(image_service)),
            transfer.build_router(TransferService(inbox), image_service),
        ],
        close=db.close,
    )
