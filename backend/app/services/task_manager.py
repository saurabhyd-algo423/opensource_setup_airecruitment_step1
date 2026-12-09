import asyncio
import uuid
import time
from typing import Dict, Optional
from models.task_models import TaskStatus, FileProgress, ProcessingStage, ProgressUpdate
from fastapi import WebSocket
import json

class TaskManager:
    def __init__(self):
        self.tasks: Dict[str, TaskStatus] = {}
        self.websockets: Dict[str, WebSocket] = {}
    
    def create_task(self, total_files: int) -> str:
        task_id = str(uuid.uuid4())
        self.tasks[task_id] = TaskStatus(
            task_id=task_id,
            total_files=total_files,
            overall_progress=0,
            files=[
                FileProgress(
                    file_id=str(uuid.uuid4()),
                    filename=f"file_{i}"
                ) for i in range(total_files)
            ],
            created_at=time.time(),
            updated_at=time.time()
        )
        return task_id
    
    def update_file_names(self, task_id: str, filenames: list):
        if task_id in self.tasks:
            for i, filename in enumerate(filenames):
                if i < len(self.tasks[task_id].files):
                    self.tasks[task_id].files[i].filename = filename
            self.tasks[task_id].updated_at = time.time()
    
    async def update_progress(self, task_id: str, file_id: str, stage: ProcessingStage, 
                             progress: int, resume_id: str = None, error: str = None,
                             jd_uploaded_at: str = None, jd_id: str = None):
        if task_id in self.tasks:
            task = self.tasks[task_id]
            for file in task.files:
                if file.file_id == file_id:
                    file.current_stage = stage
                    file.progress = progress
                    if resume_id:
                        file.resume_id = resume_id
                    if error:
                        file.error = error
                        file.current_stage = ProcessingStage.FAILED
                    break
            
            # Calculate overall progress
            total_progress = sum(f.progress for f in task.files)
            task.overall_progress = total_progress // task.total_files
            task.updated_at = time.time()
            
            # Send WebSocket update
            await self.send_update(
                task_id,
                file_id,
                stage,
                progress,
                resume_id,
                error,
                jd_uploaded_at,
                jd_id,
            )
    
    async def register_websocket(self, task_id: str, websocket: WebSocket):
        self.websockets[task_id] = websocket
    
    async def send_update(self, task_id: str, file_id: str, stage: ProcessingStage, 
                         progress: int, resume_id: str = None, error: str = None,
                         jd_uploaded_at: str = None, jd_id: str = None):
        if task_id in self.websockets:
            try:
                update = ProgressUpdate(
                    task_id=task_id,
                    file_id=file_id,
                    filename=self._get_filename(task_id, file_id),
                    stage=stage,
                    progress=progress,
                    resume_id=resume_id,
                    jd_id=jd_id,
                    jd_uploaded_at=jd_uploaded_at,
                    error=error
                )
                await self.websockets[task_id].send_json(update.dict())
            except Exception as e:
                print(f"Error sending WebSocket update: {str(e)}")
    
    def _get_filename(self, task_id: str, file_id: str) -> str:
        if task_id in self.tasks:
            for file in self.tasks[task_id].files:
                if file.file_id == file_id:
                    return file.filename
        return "unknown"
    
    def get_task_status(self, task_id: str) -> Optional[TaskStatus]:
        return self.tasks.get(task_id)
    
    def cleanup_task(self, task_id: str):
        if task_id in self.tasks:
            del self.tasks[task_id]
        if task_id in self.websockets:
            del self.websockets[task_id]

task_manager = TaskManager()
