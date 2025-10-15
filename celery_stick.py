from celery import Celery

stick = Celery('council_tasks', broker='redis://localhost:6379/0')