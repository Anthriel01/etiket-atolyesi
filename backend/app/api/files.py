from fastapi import APIRouter

from app.services.files import FileBrowser


def build_router(browser: FileBrowser) -> APIRouter:
    r = APIRouter(prefix="/api/fs")

    @r.get("")
    def entries(path: str = ""):
        return browser.list(path)

    @r.get("/drives")
    def drives():
        return browser.drives()

    return r
