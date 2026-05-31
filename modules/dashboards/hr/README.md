# Candidate Dashboard API

This module provides backend endpoints for the candidate dashboard, displaying key hiring metrics and analytics.

## Endpoints

### GET `/dashboard/`
Get complete candidate dashboard with metrics, hiring funnel, and top performing jobs.

**Query Parameters:**
- `date_from` (optional): Start date filter (ISO format)
- `date_to` (optional): End date filter (ISO format)  
- `department` (optional): Filter by department
- `job_type` (optional): Filter by job type

**Response:**
```json
{
  "success": true,
  "message": "Dashboard data retrieved successfully",
  "data": {
    "metrics": {
      "total_applicants": 1247,
      "active_jobs": 23,
      "total_applications": 3456,
      "hired_this_month": 8,
      "applicants_change_percent": 12.5,
      "applications_change_percent": 8.3,
      "hired_change_percent": 15.7
    },
    "hiring_funnel": {
      "applications": {"stage": "Applications", "count": 3456, "percentage": 100.0},
      "screening": {"stage": "Screening", "count": 1728, "percentage": 50.0},
      "interview": {"stage": "Interview", "count": 345, "percentage": 10.0},
      "offer": {"stage": "Offer", "count": 69, "percentage": 2.0},
      "hired": {"stage": "Hired", "count": 34, "percentage": 1.0}
    },
    "top_performing_jobs": [
      {
        "job_title": "Senior Frontend Developer",
        "department": "Engineering",
        "applications_count": 156,
        "interviews_count": 12,
        "offers_count": 3
      }
    ],
    "last_updated": "2024-01-15T10:30:00Z"
  }
}
```

### GET `/dashboard/summary`
Get dashboard summary for quick overview.

**Response:**
Same as `/dashboard/` but optimized for quick loading.

### GET `/dashboard/metrics/{timeframe}`
Get dashboard metrics filtered by specific timeframe.

**Path Parameters:**
- `timeframe`: One of `week`, `month`, `quarter`, `year`

**Response:**
Dashboard data filtered by the specified timeframe.

### GET `/dashboard/health`
Health check endpoint for dashboard service.

**Response:**
```json
{
  "success": true,
  "message": "Dashboard service is healthy",
  "data": {
    "status": "ok",
    "timestamp": "2024-01-15T10:30:00Z"
  }
}
```

## Authentication

All endpoints require authentication. Users must have one of the following roles:
- `ADMIN`
- `HR` 
- `MANAGER`

## Data Sources

The dashboard aggregates data from:
- `mh_candidates` - Total applicants
- `mh_jobs` - Active jobs and job performance
- `mh_applications` - Application metrics and hiring funnel
- `mh_users` - User information

## Features

- **Real-time Metrics**: Live data from database
- **Time-based Filtering**: Filter data by date ranges
- **Department Filtering**: Filter by specific departments
- **Job Type Filtering**: Filter by job types
- **Hiring Funnel**: Visual representation of application progression
- **Top Performing Jobs**: Jobs with highest application and interview rates
- **Change Tracking**: Month-over-month percentage changes
