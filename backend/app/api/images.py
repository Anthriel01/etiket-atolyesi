from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.domain.images import Box, Group, ImageLabels
from app.services.fill import FillService
from app.services.image_checks import check_images
from app.services.images import ImageService


class ProjectBody(BaseModel):
    path: str
    label: str = ""


class GroupBody(BaseModel):
    id: str
    name: str
    color: str
    key: str = ""
    w: float | None = None
    h: float | None = None


class BoxBody(BaseModel):
    id: str
    group_id: str
    x: float
    y: float
    w: float
    h: float


class LabelsBody(BaseModel):
    boxes: list[BoxBody] = []
    done: bool = False
    revision: int = 0


class ExportBody(BaseModel):
    format: str
    name: str
    split: Literal["none", "video", "mixed"] = "none"
    share: float = 0.2


class FillBody(BaseModel):
    end: str


def build_router(service: ImageService, filler: FillService | None = None) -> APIRouter:
    r = APIRouter(prefix="/api/images")

    @r.get("/projects")
    def projects():
        return service.list_projects()

    @r.post("/projects")
    def add_project(body: ProjectBody):
        return service.add_project(body.path, body.label)

    @r.delete("/projects/{id}", status_code=204)
    def remove_project(id: str):
        service.remove_project(id)

    @r.get("/projects/{id}/images")
    def images(id: str):
        return service.list_images(id)

    @r.get("/projects/{id}/groups")
    def groups(id: str):
        return service.get_groups(id)

    @r.put("/projects/{id}/groups")
    def save_groups(id: str, body: list[GroupBody]):
        return service.save_groups(id, [Group(**g.model_dump()) for g in body])

    @r.get("/projects/{id}/image")
    def image(id: str, name: str):
        return service.get_image(id, name)

    @r.put("/projects/{id}/image")
    def save_image(id: str, name: str, body: LabelsBody):
        labels = ImageLabels(
            boxes=tuple(Box(b.id, b.group_id, b.x, b.y, b.w, b.h) for b in body.boxes),
            done=body.done,
            revision=body.revision,
        )
        return service.save_image(id, name, labels)

    @r.get("/projects/{id}/file")
    def file(id: str, name: str):
        return FileResponse(service.get_file(id, name))

    @r.post("/projects/{id}/upload")
    async def upload(id: str, request: Request):
        form = await request.form()
        uploads = [*form.getlist("files"), *form.getlist("files[]")]
        payload: list[tuple[str, bytes]] = []
        try:
            for item in uploads:
                if isinstance(item, StarletteUploadFile):
                    payload.append((item.filename or "", await item.read()))
        finally:
            for item in uploads:
                if isinstance(item, StarletteUploadFile):
                    await item.close()
        return service.upload(id, payload)

    @r.get("/projects/{id}/videos")
    def videos(id: str):
        return service.videos(id)

    @r.get("/projects/{id}/checks")
    def checks(id: str):
        return check_images(service, id)

    if filler:

        @r.post("/projects/{id}/fill")
        def fill(id: str, body: FillBody):
            return filler.fill(id, body.end)

    @r.get("/projects/{id}/exports")
    def exports(id: str):
        return service.exports(id)

    @r.post("/projects/{id}/export")
    def export(id: str, body: ExportBody):
        return service.export(id, body.format, body.name, body.split, body.share)

    return r
