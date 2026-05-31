
FROM public.ecr.aws/lambda/python:3.13-x86_64

COPY . ${LAMBDA_TASK_ROOT}

RUN pip3 install -r requirements.txt --target ${LAMBDA_TASK_ROOT} --no-cache-dir

CMD ["main.lambda_handler"]

# FROM python:3.11-slim

# WORKDIR /app

# COPY requirements.txt .
# RUN pip install --no-cache-dir -r requirements.txt

# COPY . .

# EXPOSE 8000

# # Run FastAPI via Uvicorn
# # CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
# CMD ["python", "main.py"]
