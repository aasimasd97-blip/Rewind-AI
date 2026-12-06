"""Project import, inspection, file tree, and dependency graph endpoints."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.api.serializers import serialize_project
from app.database.models import ProjectRecord
from app.database.session import get_db
from app.engines.project_intelligence import ProjectIntelligenceEngine
from app.schemas.project import (
    DependencyGraphResponse,
    FileContentResponse,
    FileNode,
    ProjectImportGitRequest,
    ProjectImportLocalRequest,
    ProjectResponse,
)
from app.security.path_guard import SecurityViolationError


router = APIRouter(prefix="/api/projects", tags=["projects"])
engine = ProjectIntelligenceEngine()


@router.post("/import/local", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def import_local_project(
    payload: ProjectImportLocalRequest, db: Session = Depends(get_db)
) -> ProjectResponse:
    try:
        project_id, name, src, ws, snap_hash = engine.import_local_directory(
            payload.directory_path, payload.name
        )
        report = engine.analyze_project(project_id, name, ws, src)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SecurityViolationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    rec = ProjectRecord(
        id=project_id,
        name=name,
        source_type="local",
        source_path=str(src),
        workspace_path=str(ws),
        language=report.programming_language,
        framework=report.detected_framework,
        project_type=report.project_type,
        entry_point=report.entry_point,
        snapshot_hash=snap_hash,
        intelligence_json=report.model_dump_json(),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return serialize_project(rec)


@router.post("/import/zip", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def import_zip_project(
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Only .zip archives are accepted.")

    tmp_dir = Path(tempfile.mkdtemp(prefix="rewind_zip_"))
    tmp_zip = tmp_dir / "upload.zip"
    try:
        with tmp_zip.open("wb") as out:
            shutil.copyfileobj(file.file, out)
        project_id, proj_name, src, ws, snap_hash = engine.import_zip_archive(
            tmp_zip, file.filename, name
        )
        report = engine.analyze_project(project_id, proj_name, ws, src)
    except SecurityViolationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid ZIP archive: {exc}") from exc
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    rec = ProjectRecord(
        id=project_id,
        name=proj_name,
        source_type="zip",
        source_path=str(src),
        workspace_path=str(ws),
        language=report.programming_language,
        framework=report.detected_framework,
        project_type=report.project_type,
        entry_point=report.entry_point,
        snapshot_hash=snap_hash,
        intelligence_json=report.model_dump_json(),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return serialize_project(rec)


@router.post("/import/git", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def import_git_project(
    payload: ProjectImportGitRequest, db: Session = Depends(get_db)
) -> ProjectResponse:
    try:
        project_id, proj_name, url, ws, snap_hash = engine.import_git_repository(
            repo_url=payload.repo_url,
            authorized=payload.authorized,
            branch=payload.branch,
            name=payload.name,
        )
        report = engine.analyze_project(project_id, proj_name, ws, ws)
    except SecurityViolationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    rec = ProjectRecord(
        id=project_id,
        name=proj_name,
        source_type="git",
        source_path=url,
        workspace_path=str(ws),
        language=report.programming_language,
        framework=report.detected_framework,
        project_type=report.project_type,
        entry_point=report.entry_point,
        snapshot_hash=snap_hash,
        intelligence_json=report.model_dump_json(),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return serialize_project(rec)


@router.get("", response_model=list[ProjectResponse])
def list_projects(db: Session = Depends(get_db)) -> list[ProjectResponse]:
    rows = db.query(ProjectRecord).order_by(ProjectRecord.created_at.desc()).all()
    return [serialize_project(r) for r in rows]


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: str, db: Session = Depends(get_db)) -> ProjectResponse:
    rec = db.query(ProjectRecord).filter(ProjectRecord.id == project_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Project not found.")
    return serialize_project(rec)


@router.get("/{project_id}/tree", response_model=FileNode)
def get_project_tree(project_id: str, db: Session = Depends(get_db)) -> FileNode:
    rec = db.query(ProjectRecord).filter(ProjectRecord.id == project_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Project not found.")
    return engine.build_file_tree(Path(rec.workspace_path))


@router.get("/{project_id}/file", response_model=FileContentResponse)
def get_project_file(
    project_id: str,
    path: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> FileContentResponse:
    rec = db.query(ProjectRecord).filter(ProjectRecord.id == project_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Project not found.")
    try:
        return engine.read_project_file(project_id, Path(rec.workspace_path), path)
    except SecurityViolationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{project_id}/graph", response_model=DependencyGraphResponse)
def get_project_graph(
    project_id: str, db: Session = Depends(get_db)
) -> DependencyGraphResponse:
    rec = db.query(ProjectRecord).filter(ProjectRecord.id == project_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Project not found.")
    proj = serialize_project(rec)
    if proj.intelligence.internal_dependency_graph:
        return proj.intelligence.internal_dependency_graph
    return DependencyGraphResponse(project_id=project_id)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, db: Session = Depends(get_db)) -> None:
    rec = db.query(ProjectRecord).filter(ProjectRecord.id == project_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Project not found.")
    ws = Path(rec.workspace_path).parent
    if ws.exists() and "projects" in ws.parts:
        shutil.rmtree(ws, ignore_errors=True)
    db.delete(rec)
    db.commit()
