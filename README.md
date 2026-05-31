#  MustHire — AI-Powered Recruitment Platform

> **Intelligent Job Marketplace** | FastAPI + PostgreSQL + Google Gemini + AWS

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green.svg)](https://fastapi.tiangolo.com)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15+-blue.svg)](https://postgresql.org)
[![Docker](https://img.shields.io/badge/Docker-Ready-blue.svg)](https://docker.com)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

##  Overview

**MustHire** is a production-grade, end-to-end AI recruitment platform that automates the full hiring lifecycle — from job posting to final candidate selection. Built for **Must Company (Singapore)**, it combines cutting-edge LLM technology with enterprise-grade security to deliver an Intelligent Job Marketplace.

###  The Problem It Solves
Traditional ATS (Applicant Tracking Systems) are manual, slow, and biased. MustHire automates:
- Resume screening (minutes → seconds)
- Interview scheduling and conducting
- Candidate scoring and ranking
- Job description creation

---

##  Core Features

###  1. AI Resume Matching
- **Google Gemini function calling** for structured JSON scoring
- Auto-scores candidates **0–100** against job descriptions
- Identifies matching and missing skills
- Generates hiring recommendations
- File: `modules/resume/`

###  2. AI Interview Pipeline
- Auto-generates questions by difficulty: **easy / medium / difficult**
- Records candidate audio answers
- **AI transcription** of audio responses
- Weighted scoring system (difficult = higher weight)
- Communication score + detailed AI remarks
- File: `modules/ai_interview/`

###  3. AI Job Description Generator
- HR types free text → **Gemini outputs full structured JD**
- Saves hours of manual JD writing
- File: `modules/ai_automation/create_jd.py`

###  4. Candidate Recommendation Engine
- Weighted scoring algorithm:
  - **30%** Tech stack match
  - **30%** Experience match
  - **40%** Skills match
  - **+1% bonus** for extra experience
- File: `modules/recomendation/`

###  5. Autocreate from PDF Resume
- HR uploads PDF → system **automatically**:
  - Creates user + candidate profile
  - Extracts skills, experience, education
  - Stores resume on AWS S3
- File: `modules/autocreate/`

###  6. AI Interview Reports (HTML/PDF)
- Detailed post-interview reports
- Scores, transcriptions, AI remarks
- Secured via Google OAuth (Must Company emails only)
- File: `modules/ai_report/`

###  7. LinkedIn Integration
- Publish jobs directly to **LinkedIn as UGC posts**
- One-click job broadcasting
- File: `modules/linkedin/`

###  8. Secure Resume Sharing
- Public share URL per resume (`share_resume_url`)
- No login required for secure resume view
- File: `modules/auth/resume_view_browser.py`

###  9. Role-Based Dashboards
| Dashboard | Users | Features |
|---|---|---|
| **HR Dashboard** | HR Managers | Hiring funnel, metrics, top jobs |
| **Candidate Dashboard** | Applicants | Applications, trends, response rate |
| **Manager Dashboard** | Team Managers | Team-level hiring analytics |

File: `modules/dashboards/`

###  10. Enterprise Security
- **JWT Authentication** + **Google OAuth**
- **CSRF Protection** (`modules/utils/cfrf_token.py`)
- **Rate Limiting**
- **Session idle timeout**
- **Domain-based permissions** (Admin/HR/Manager/Candidate)
- File: `core/security.py`, `core/permissions.py`

---

##  Project Architecture

```
musthire-ATS-Project/
│
├── main.py                  # FastAPI app entry point
├── bootstrap.py             # App initialization & startup
├── api.py                   # API router registration
│
├── core/                    # App-wide configuration
│   ├── config.py            # Environment variables & settings
│   ├── security.py          # JWT, password hashing
│   ├── permissions.py       # Role-based access control
│   ├── ai_provider.py       # Google Gemini AI client
│   ├── schemas.py           # Shared Pydantic schemas
│   ├── deps.py              # FastAPI dependencies
│   ├── mailer.py            # Email service
│   └── constants.py         # App-wide constants
│
├── db/                      # Database layer
│   ├── postgresql.py        # PostgreSQL connection (SQLAlchemy)
│   ├── dynamodb.py          # AWS DynamoDB client
│   ├── create_tables.py     # Table creation scripts
│   └── migrations/          # Schema migration scripts
│
├── modules/                 # Feature modules (Domain-Driven)
│   ├── auth/                # Authentication & authorization
│   ├── jobs/                # Job posting & management
│   ├── candidate/           # Candidate profiles
│   ├── applications/        # Job applications & scoring
│   ├── ai_interview/        # AI-conducted interviews
│   ├── ai_automation/       # JD generation, data extraction
│   ├── ai_report/           # Interview reports (HTML/PDF)
│   ├── autocreate/          # PDF → profile auto-creation
│   ├── recomendation/       # Candidate recommendation engine
│   ├── linkedin/            # LinkedIn API integration
│   ├── interviews/          # Manual interview scheduling
│   ├── dashboards/          # HR, Manager, Candidate dashboards
│   ├── resume/              # Resume management & AI matching
│   ├── departments/         # Company departments
│   ├── categories/          # Job categories
│   └── utils/               # Shared utilities
│
├── dependencies/            # App-level dependencies
├── scripts/                 # Database migration scripts
└── tests/                   # Comprehensive test suite (19 test files)
```

---

##  Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Framework** | FastAPI (Python) | High-performance async API |
| **Database** | PostgreSQL | Primary relational database |
| **NoSQL** | AWS DynamoDB | Session & token storage |
| **AI/LLM** | Google Gemini | Resume matching, JD generation, interviews |
| **LLM Framework** | LangChain | AI pipeline orchestration |
| **Storage** | AWS S3 | Resume & audio file storage |
| **Deployment** | AWS Lambda + Mangum | Serverless deployment |
| **Auth** | JWT + Google OAuth | Authentication |
| **Email** | SMTP Mailer | Notifications |
| **Containerization** | Docker | Container deployment |
| **Testing** | Pytest | 19 test modules |
| **Calendar** | Google Calendar API | Interview scheduling |
| **Social** | LinkedIn UGC API | Job broadcasting |

---

## ⚡ Quick Start

### Prerequisites
```
Python 3.10+
PostgreSQL 15+
Docker (optional)
Google Gemini API Key
AWS Account (S3 + DynamoDB)
```

### 1. Clone the Repository
```bash
git clone https://github.com/saroshkhan111/musthire-ATS-Project.git
cd musthire-ATS-Project
```

### 2. Create Virtual Environment
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Setup Environment Variables
Create a `.env` file in the root directory:
```env
# Database
DATABASE_URL=postgresql://user:password@localhost:5432/musthire

# AI
GEMINI_API_KEY=your_gemini_api_key

# Security
JWT_SECRET_KEY=your_jwt_secret_key
JWT_ALGORITHM=HS256

# Google OAuth
GOOGLE_CLIENT_ID=your_google_client_id
GOOGLE_CLIENT_SECRET=your_google_client_secret

# AWS
AWS_ACCESS_KEY_ID=your_aws_access_key
AWS_SECRET_ACCESS_KEY=your_aws_secret_key
AWS_REGION=us-east-1
AWS_S3_BUCKET=your_s3_bucket

# LinkedIn
LINKEDIN_ACCESS_TOKEN=your_linkedin_token

# Email
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_email
SMTP_PASSWORD=your_password
```

### 5. Run Database Migrations
```bash
python db/create_tables.py
```

### 6. Start the Server
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 7. Open API Docs
```
http://localhost:8000/docs        # Swagger UI
http://localhost:8000/redoc       # ReDoc
```

---

##  Docker Deployment

```bash
# Build image
docker build -t musthire-backend .

# Run container
docker run -p 8000:8000 --env-file .env musthire-backend
```

---

##  Running Tests

```bash
# Run all tests
python run_tests.py

# Run specific test
pytest tests/test_ai_interview.py -v

# Run with coverage
pytest --cov=. tests/
```

### Test Coverage
| Module | Test File |
|---|---|
| AI Automation | `test_ai_automation.py` |
| AI Interview | `test_ai_interview.py` |
| AI Reports | `test_ai_report.py` |
| Applications | `test_applications.py` |
| Authentication | `test_auth.py` |
| Candidates | `test_candidates.py` |
| Dashboards | `test_dashboards.py` |
| Jobs | `test_jobs.py` |
| Resume | `test_resume.py` |
| + 10 more... | |

---

##  API Endpoints Overview

| Module | Base Route | Description |
|---|---|---|
| Auth | `/auth` | Login, register, OAuth |
| Jobs | `/jobs` | CRUD + AI JD generation |
| Applications | `/applications` | Apply, score, track |
| AI Interview | `/ai-interview` | Conduct AI interviews |
| AI Report | `/ai-report` | Generate interview reports |
| Candidates | `/candidates` | Candidate management |
| Recommendation | `/recommendation` | AI candidate ranking |
| LinkedIn | `/linkedin` | Publish jobs |
| Dashboards | `/dashboard` | HR/Manager/Candidate stats |
| Autocreate | `/autocreate` | PDF → profile creation |

---

##  Author

**Sarosh Khan** — AI Engineer @ Must Company

- 📧 Email: saroshkhan824@gmail.com
- 🔗 GitHub:   [github.com/saroshkhan111](https://github.com/saroshkhan111)
- 💼 LinkedIn: [linkedin.com/in/saroshkhan](https://linkedin.com/in/saroshkhan)

---

##  License

This project is licensed under the MIT License.

---

*Built with  using FastAPI + Google Gemini + PostgreSQL*
