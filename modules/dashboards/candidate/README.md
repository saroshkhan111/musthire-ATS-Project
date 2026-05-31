# Candidate Personal Dashboard API

This module provides backend endpoints for the candidate's personal dashboard, displaying their own application metrics and progress tracking.

## Overview

The candidate dashboard is designed for individual users to track their own job application progress, view their application trends, and monitor their success rates. This is a personalized dashboard that shows only the candidate's own data.

## Endpoints

### GET `/candidate-dashboard/`
Get complete candidate dashboard with personal metrics, application trends, and recent applications.

**Query Parameters:**
- `date_from` (optional): Start date filter (ISO format)
- `date_to` (optional): End date filter (ISO format)  
- `status` (optional): Filter by application status

**Response:**
```json
{
  "success": true,
  "message": "Your dashboard data retrieved successfully",
  "data": {
    "metrics": {
      "total_applications": 15,
      "active_applications": 8,
      "interviews": 3,
      "response_rate": 67.0,
      "applications_change_percent": 12.0,
      "interviews_change_percent": 50.0,
      "response_rate_change_percent": -3.0
    },
    "application_trend": [
      {
        "month": "Jan",
        "applications_count": 3
      },
      {
        "month": "Dec", 
        "applications_count": 4
      }
    ],
    "application_status": [
      {
        "status": "pending",
        "count": 6,
        "percentage": 40.0,
        "color": "yellow"
      },
      {
        "status": "interview",
        "count": 3,
        "percentage": 20.0,
        "color": "purple"
      },
      {
        "status": "accepted",
        "count": 1,
        "percentage": 6.7,
        "color": "green"
      },
      {
        "status": "rejected",
        "count": 5,
        "percentage": 33.3,
        "color": "red"
      }
    ],
    "recent_applications": [
      {
        "job_title": "Senior Frontend Developer",
        "company": "Engineering",
        "status": "interview",
        "applied_date": "2024-01-15T10:30:00Z",
        "last_updated": "2024-01-16T14:20:00Z"
      }
    ],
    "last_updated": "2024-01-15T10:30:00Z"
  }
}
```

### GET `/candidate-dashboard/summary`
Get candidate dashboard summary for quick overview.

**Response:**
Same as `/candidate-dashboard/` but optimized for quick loading.

### GET `/candidate-dashboard/metrics/{timeframe}`
Get candidate metrics filtered by specific timeframe.

**Path Parameters:**
- `timeframe`: One of `week`, `month`, `quarter`, `year`

**Response:**
Dashboard data filtered by the specified timeframe.

### GET `/candidate-dashboard/applications`
Get candidate's recent applications with optional filtering.

**Query Parameters:**
- `status` (optional): Filter by application status
- `limit` (optional): Number of applications to return (1-50, default: 10)

**Response:**
```json
{
  "success": true,
  "message": "Your applications retrieved successfully",
  "data": {
    "applications": [
      {
        "job_title": "Senior Frontend Developer",
        "company": "Engineering",
        "status": "interview",
        "applied_date": "2024-01-15T10:30:00Z",
        "last_updated": "2024-01-16T14:20:00Z"
      }
    ],
    "total_count": 1
  }
}
```

### GET `/candidate-dashboard/health`
Health check endpoint for candidate dashboard service.

**Response:**
```json
{
  "success": true,
  "message": "Candidate dashboard service is healthy",
  "data": {
    "status": "ok",
    "timestamp": "2024-01-15T10:30:00Z"
  }
}
```

## Authentication & Authorization

- **Authentication Required**: All endpoints require valid JWT token
- **Role Restriction**: Only users with `CANDIDATE` role can access these endpoints
- **Data Isolation**: Each candidate can only see their own application data

## Key Features

### Personal Metrics
- **Total Applications**: Count of all applications submitted
- **Active Applications**: Applications currently in progress (pending, screening, interview)
- **Interviews**: Number of applications that reached interview stage
- **Response Rate**: Percentage of applications that received responses
- **Change Tracking**: Month-over-month percentage changes for all metrics

### Application Trends
- **Monthly Trends**: Application count over the last 6 months
- **Visual Representation**: Data formatted for chart visualization
- **Time-based Filtering**: Filter trends by date ranges

### Application Status Breakdown
- **Status Categories**: Pending, Screening, Interview, Offer, Hired, Rejected
- **Counts & Percentages**: Number and percentage for each status
- **Color Coding**: Predefined colors for UI visualization

### Recent Applications
- **Job Details**: Job title and company/department
- **Status Tracking**: Current application status
- **Timestamps**: Application and last update dates
- **Filtering**: Filter by status and limit results

## Data Sources

The dashboard aggregates data from:
- `mh_applications` - User's application records
- `mh_jobs` - Job information for applications
- `mh_users` - User information

## Error Handling

- **403 Forbidden**: Non-candidate users attempting to access endpoints
- **400 Bad Request**: Invalid timeframe or parameter values
- **500 Internal Server Error**: Database or server errors
- **Graceful Degradation**: Returns default values when data is unavailable

## Usage Examples

### Get Personal Dashboard
```bash
GET /candidate-dashboard/
Authorization: Bearer <jwt_token>
```

### Get Applications for Last Month
```bash
GET /candidate-dashboard/metrics/month
Authorization: Bearer <jwt_token>
```

### Get Recent Applications
```bash
GET /candidate-dashboard/applications?limit=5&status=interview
Authorization: Bearer <jwt_token>
```

## Response Format

All endpoints return a consistent `ServiceResult` format:
- `success`: Boolean indicating operation success
- `message`: Human-readable message
- `data`: Response data (null on error)
- `status_code`: HTTP status code (on error)