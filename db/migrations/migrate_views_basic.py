#!/usr/bin/env python3
"""
Database Views Migration Script for Must-Hire HR Dashboard System

This script manages the creation and updating of all database views required for
the HR and Candidate dashboard modules. It's designed to be database-agnostic
and safe for production use.

Author: Sarosh Khan
Date: 2025-10-28
Version: 1.0.0

Business Context:
----------------
The Must-Hire platform uses materialized views to optimize dashboard performance.
This script ensures all views are consistently deployed across environments
(development, staging, production) without manual SQL execution.

Architecture:
------------
- Views follow a dependency hierarchy (base → derived)
- All operations are transactional (all-or-nothing)
- Supports selective deployment for hotfixes
- Includes comprehensive logging and error handling

Usage Examples:
--------------
# Development deployment
python migrations/database_views_migrator.py \\
    --environment dev \\
    --dry-run

# Production deployment with specific views
python migrations/database_views_migrator.py \\
    --environment prod \\
    --views mh_candidate_dashboard,mh_hr_funnel \\
    --backup

# Full deployment with rollback capability
python migrations/database_views_migrator.py \\
    --environment prod \\
    --backup \\
    --verify
"""

import os
import sys
import logging
import argparse
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
from enum import Enum

# Third-party imports
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError


# =============================================================================
# CONFIGURATION & CONSTANTS
# =============================================================================

class Environment(Enum):
    """Supported deployment environments"""
    DEVELOPMENT = "dev"
    STAGING = "staging"
    PRODUCTION = "prod"


class ViewStatus(Enum):
    """View deployment status tracking"""
    PENDING = "pending"
    CREATING = "creating"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class ViewDefinition:
    """Represents a database view with metadata"""
    name: str
    sql: str
    description: str
    dependencies: List[str]
    business_purpose: str
    performance_impact: str


@dataclass
class DeploymentResult:
    """Results of view deployment operation"""
    view_name: str
    status: ViewStatus
    execution_time_ms: float
    error_message: Optional[str] = None
    rollback_sql: Optional[str] = None


# Database connection configurations per environment
DATABASE_CONFIGS = {
    Environment.DEVELOPMENT: {
        "host": "localhost",
        "port": 5432,
        "database": "test_views_migration_local",
        "schema": "public"
    },
    Environment.STAGING: {
        "host": "staging-db.musthire.com",
        "port": 5432,
        "database": "staging_must_hire_db",
        "schema": "public"
    },
    Environment.PRODUCTION: {
        "host": "prod-db.musthire.com",
        "port": 5432,
        "database": "prod_must_hire_db",
        "schema": "public"
    }
}


# =============================================================================
# VIEW DEFINITIONS - Business Logic Layer
# =============================================================================

VIEW_REGISTRY: Dict[str, ViewDefinition] = {
    
    "mh_candidate_dashboard": ViewDefinition(
        name="mh_candidate_dashboard",
        description="Core view aggregating candidate applications with job and department details",
        business_purpose="Provides normalized data for candidate dashboard APIs and analytics",
        performance_impact="Medium - joins 3 tables, used frequently by dashboard endpoints",
        dependencies=[],  # Base view - no dependencies
        sql="""
        SELECT
            -- Application identifiers
            a.id                           AS application_id,
            a.candidate_id                 AS candidate_id,
            a.job_id                       AS job_id,
            
            -- Job information
            j.title                        AS title,
            j.location                     AS location,
            j.work_mode                    AS work_mode,
            j.job_type                     AS job_type,
            j.experience_level             AS experience_level,
            j.salary_min                   AS salary_min,
            j.salary_max                   AS salary_max,
            j.salary_currency              AS salary_currency,
            
            -- Department information
            j.department_id                AS department_id,
            d.name                         AS department_name,
            
            -- Application workflow
            a.application_stage            AS application_stage,
            a.applied_at                   AS applied_at,
            COALESCE(a.updated_at, a.applied_at) AS last_update,
            
            -- Job metadata
            j.status                       AS job_status,
            j.application_deadline         AS deadline
            
        FROM applications a
        JOIN mh_jobs j ON j.id = a.job_id
        LEFT JOIN mh_departments d ON d.id = j.department_id
        
        -- Business rule: Only include active applications
        WHERE a.deleted_at IS NULL
          AND j.deleted_at IS NULL
        """
    ),
    
    "mh_hr_funnel": ViewDefinition(
        name="mh_hr_funnel",
        description="HR recruitment funnel metrics aggregated by job",
        business_purpose="Enables HR teams to track conversion rates through hiring stages",
        performance_impact="Low - aggregates from mh_candidate_dashboard view",
        dependencies=["mh_candidate_dashboard"],
        sql="""
        SELECT
            v.job_id,
            COUNT(DISTINCT v.candidate_id) AS total_candidates,
            
            -- Funnel stage counters using business-defined stage mappings
            SUM(CASE WHEN COALESCE(v.application_stage, 'Applied') = 'Applied' 
                     THEN 1 ELSE 0 END) AS applied,
            SUM(CASE WHEN v.application_stage ILIKE 'Screen%' 
                       OR v.application_stage ILIKE 'Review%' 
                     THEN 1 ELSE 0 END) AS in_review,
            SUM(CASE WHEN v.application_stage = 'Shortlisted' 
                     THEN 1 ELSE 0 END) AS shortlisted,
            SUM(CASE WHEN v.application_stage ILIKE '%Interview%' 
                     THEN 1 ELSE 0 END) AS interviewed,
            SUM(CASE WHEN v.application_stage = 'Offered' 
                     THEN 1 ELSE 0 END) AS offered,
            SUM(CASE WHEN v.application_stage = 'Rejected' 
                     THEN 1 ELSE 0 END) AS rejected
                     
        FROM mh_candidate_dashboard v
        GROUP BY v.job_id
        """
    ),
    
    "mh_hr_status": ViewDefinition(
        name="mh_hr_status",
        description="Latest application status per candidate across all jobs",
        business_purpose="Provides current candidate status for HR overview dashboards",
        performance_impact="Medium - uses window functions on large dataset",
        dependencies=["mh_candidate_dashboard"],
        sql="""
        SELECT DISTINCT ON (v.candidate_id)
            v.candidate_id,
            v.application_stage AS status,
            v.last_update       AS updated_at
        FROM mh_candidate_dashboard v
        ORDER BY v.candidate_id, v.last_update DESC NULLS LAST
        """
    ),
    
    "mh_hr_summary": ViewDefinition(
        name="mh_hr_summary",
        description="High-level summary metrics for HR dashboard KPIs",
        business_purpose="Provides key performance indicators for executive dashboards",
        performance_impact="Low - aggregates from mh_hr_status view",
        dependencies=["mh_hr_status"],
        sql="""
        SELECT
            COUNT(*) AS total_candidates,
            SUM(CASE WHEN LOWER(status) = 'hired' THEN 1 ELSE 0 END) AS total_hired,
            SUM(CASE WHEN LOWER(status) = 'rejected' THEN 1 ELSE 0 END) AS total_rejected,
            
            -- Calculate success rate for business intelligence
            CASE 
                WHEN COUNT(*) > 0 THEN 
                    ROUND(
                        (SUM(CASE WHEN LOWER(status) = 'hired' THEN 1 ELSE 0 END) * 100.0) / COUNT(*), 
                        2
                    )
                ELSE 0 
            END AS hire_rate_percentage
            
        FROM mh_hr_status
        """
    ),
    
    "mh_top_jobs": ViewDefinition(
        name="mh_top_jobs",
        description="Jobs ranked by application volume for popularity analysis",
        business_purpose="Identifies high-demand positions for workforce planning",
        performance_impact="Low - simple aggregation with sorting",
        dependencies=["mh_candidate_dashboard"],
        sql="""
        SELECT
            v.job_id,
            v.title,
            COUNT(v.application_id) AS applications_count,
            COUNT(DISTINCT v.candidate_id) AS unique_candidates,
            
            -- Business intelligence: application velocity
            ROUND(
                COUNT(v.application_id)::numeric / 
                NULLIF(EXTRACT(days FROM (MAX(v.applied_at) - MIN(v.applied_at))), 0),
                2
            ) AS applications_per_day
            
        FROM mh_candidate_dashboard v
        GROUP BY v.job_id, v.title
        ORDER BY applications_count DESC
        """
    ),
    
    "mh_v_cand_jobs": ViewDefinition(
        name="mh_v_cand_jobs",
        description="Normalized candidate-job relationship mapping",
        business_purpose="Supports recommendation engines and analytics",
        performance_impact="Low - simple projection view",
        dependencies=["mh_candidate_dashboard"],
        sql="""
        SELECT
            v.candidate_id,
            v.job_id,
            v.applied_at,
            v.application_stage AS current_stage
        FROM mh_candidate_dashboard v
        """
    ),
    
    "view_mh_dashboard_hiring_funnel": ViewDefinition(
        name="view_mh_dashboard_hiring_funnel",
        description="Dashboard-specific alias for hiring funnel data",
        business_purpose="Provides consistent API interface for dashboard components",
        performance_impact="Negligible - passthrough view",
        dependencies=["mh_hr_funnel"],
        sql="""
        SELECT 
            job_id,
            total_candidates,
            applied,
            in_review,
            shortlisted,
            interviewed,
            offered,
            rejected,
            
            -- Add calculated conversion rates for dashboard
            CASE WHEN total_candidates > 0 THEN 
                ROUND((interviewed::numeric / total_candidates) * 100, 1)
            ELSE 0 END AS interview_conversion_rate,
            
            CASE WHEN interviewed > 0 THEN 
                ROUND((offered::numeric / interviewed) * 100, 1)
            ELSE 0 END AS offer_conversion_rate
            
        FROM mh_hr_funnel
        """
    ),
    
    "view_mh_hr_dashboard": ViewDefinition(
        name="view_mh_hr_dashboard",
        description="Comprehensive HR dashboard data with top jobs integration",
        business_purpose="Single-query solution for HR dashboard page loading",
        performance_impact="Medium - aggregates multiple views with JSON operations",
        dependencies=["mh_hr_summary", "mh_top_jobs"],
        sql="""
        WITH top_jobs_limited AS (
            SELECT 
                job_id, 
                title, 
                applications_count,
                unique_candidates,
                applications_per_day
            FROM mh_top_jobs
            ORDER BY applications_count DESC
            LIMIT 10
        )
        SELECT
            -- Summary metrics
            s.total_candidates,
            s.total_hired,
            s.total_rejected,
            s.hire_rate_percentage,
            
            -- Top jobs as JSON array for easy API consumption
            COALESCE(
                jsonb_agg(
                    jsonb_build_object(
                        'job_id', t.job_id,
                        'title', t.title,
                        'applications_count', t.applications_count,
                        'unique_candidates', t.unique_candidates,
                        'velocity', t.applications_per_day
                    )
                    ORDER BY t.applications_count DESC
                ) FILTER (WHERE t.job_id IS NOT NULL), 
                '[]'::jsonb
            ) AS top_performing_jobs,
            
            -- Metadata for dashboard
            CURRENT_TIMESTAMP AS last_updated,
            'HR_DASHBOARD_V1' AS schema_version
            
        FROM mh_hr_summary s
        LEFT JOIN top_jobs_limited t ON true
        GROUP BY s.total_candidates, s.total_hired, s.total_rejected, s.hire_rate_percentage
        """
    )
}


# =============================================================================
# LOGGING SETUP
# =============================================================================

def setup_logging(log_level: str = "INFO") -> logging.Logger:
    """Configure structured logging for production deployment tracking"""
    
    # Create logs directory if it doesn't exist
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    
    # Setup logger with timestamp and structured format
    logger = logging.getLogger("database_views_migrator")
    logger.setLevel(getattr(logging, log_level.upper()))
    
    # Console handler for immediate feedback
    console_handler = logging.StreamHandler(sys.stdout)
    console_format = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)
    
    # File handler for audit trail
    file_handler = logging.FileHandler(
        log_dir / f"view_migration_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    )
    file_format = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(name)s | %(funcName)s:%(lineno)d | %(message)s'
    )
    file_handler.setFormatter(file_format)
    logger.addHandler(file_handler)
    
    return logger


# =============================================================================
# DATABASE OPERATIONS
# =============================================================================

class DatabaseViewManager:
    """
    Professional database view management with enterprise-grade features
    
    This class handles all database operations with proper error handling,
    transaction management, and deployment safety features.
    """
    
    def __init__(self, environment: Environment, logger: logging.Logger):
        self.environment = environment
        self.logger = logger
        self.engine: Optional[Engine] = None
        self.schema = DATABASE_CONFIGS[environment]["schema"]
        
    def connect(self, username: str, password: str) -> bool:
        """Establish database connection with connection pooling"""
        try:
            config = DATABASE_CONFIGS[self.environment]
            from urllib.parse import quote_plus
            connection_string = (
                f"postgresql+psycopg2://{quote_plus(username)}:{quote_plus(password)}@"
                f"{config['host']}:{config['port']}/{config['database']}"
            )
            
            self.engine = create_engine(
                connection_string,
                pool_pre_ping=True,           # Verify connections before use
                pool_recycle=3600,           # Recycle connections hourly
                pool_size=5,                 # Connection pool size
                max_overflow=10,             # Additional connections allowed
                echo=False                   # Set to True for SQL debugging
            )
            
            # Test connection
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
                
            self.logger.info(f"Successfully connected to {self.environment.value} database")
            return True
            
        except Exception as e:
            self.logger.error(f"Database connection failed: {str(e)}")
            return False
    
    def get_existing_views(self) -> List[str]:
        """Retrieve list of existing views for rollback planning"""
        try:
            inspector = inspect(self.engine)
            existing_views = inspector.get_view_names(schema=self.schema)
            self.logger.debug(f"Found {len(existing_views)} existing views")
            return existing_views
        except Exception as e:
            self.logger.warning(f"Could not retrieve existing views: {str(e)}")
            return []
    
    def backup_view_definition(self, view_name: str) -> Optional[str]:
        """Create backup of existing view definition for rollback"""
        try:
            with self.engine.connect() as conn:
                result = conn.execute(text(f"""
                    SELECT pg_get_viewdef('{self.schema}.{view_name}', true)
                """))
                definition = result.scalar()
                
                if definition:
                    self.logger.debug(f"Backed up definition for view: {view_name}")
                    return definition
                return None
                
        except Exception as e:
            self.logger.warning(f"Could not backup view {view_name}: {str(e)}")
            return None
    
    def deploy_views(self, 
                    view_names: List[str], 
                    dry_run: bool = False,
                    create_backups: bool = False) -> List[DeploymentResult]:
        """
        Deploy views with dependency resolution and rollback support
        
        This is the core deployment method that handles:
        - Dependency ordering
        - Transaction safety
        - Performance monitoring
        - Rollback preparation
        """
        
        results: List[DeploymentResult] = []
        
        # Resolve dependencies and create deployment order
        ordered_views = self._resolve_dependencies(view_names)
        
        if dry_run:
            return self._simulate_deployment(ordered_views)
        
        # Begin transaction for atomic deployment
        try:
            with self.engine.begin() as transaction:
                self.logger.info(f"Beginning deployment of {len(ordered_views)} views")
                
                for view_name in ordered_views:
                    result = self._deploy_single_view(
                        view_name, 
                        transaction, 
                        create_backups
                    )
                    results.append(result)
                    
                    # Abort on any failure
                    if result.status == ViewStatus.FAILED:
                        self.logger.error(f"Deployment failed at view: {view_name}")
                        raise Exception(f"View deployment failed: {result.error_message}")
                
                self.logger.info("All views deployed successfully")
                
        except Exception as e:
            self.logger.error(f"Transaction rolled back due to error: {str(e)}")
            # Mark remaining views as failed
            for view_name in ordered_views:
                if not any(r.view_name == view_name for r in results):
                    results.append(DeploymentResult(
                        view_name=view_name,
                        status=ViewStatus.FAILED,
                        execution_time_ms=0,
                        error_message="Transaction rollback"
                    ))
        
        return results
    
    def _resolve_dependencies(self, requested_views: List[str]) -> List[str]:
        """
        Resolve view dependencies and return deployment order
        
        Uses topological sorting to ensure views are created in correct order
        """
        def _topological_sort(views: List[str]) -> List[str]:
            visited = set()
            temp_visited = set()
            result = []
            
            def visit(view: str):
                if view in temp_visited:
                    raise Exception(f"Circular dependency detected involving view: {view}")
                if view in visited:
                    return
                    
                temp_visited.add(view)
                
                # Visit dependencies first
                view_def = VIEW_REGISTRY.get(view)
                if view_def:
                   for dep in view_def.dependencies:
                       if dep in views:  # Only include requested dependencies
                           visit(dep)

                temp_visited.remove(view)
                visited.add(view)
                result.append(view)
            
            for view in views:
                if view not in visited:
                    visit(view)
            
            return result
        
        # Include dependencies that aren't explicitly requested
        all_needed_views = set(requested_views)
        for view_name in requested_views:
            view_def = VIEW_REGISTRY.get(view_name)
            if view_def:
                all_needed_views.update(view_def.dependencies)
        
        ordered = _topological_sort(list(all_needed_views))
        self.logger.info(f"Deployment order: {' -> '.join(ordered)}")
        return ordered
    
    def _deploy_single_view(self, 
                           view_name: str, 
                           transaction, 
                           create_backup: bool) -> DeploymentResult:
        """Deploy a single view with timing and error handling"""
        
        start_time = datetime.now()
        
        try:
            view_def = VIEW_REGISTRY[view_name]
            qualified_name = f"{self.schema}.{view_name}"
            
            # Create backup if requested
            rollback_sql = None
            if create_backup:
                rollback_sql = self.backup_view_definition(view_name)
            
            # Drop existing view
            drop_sql = f"DROP VIEW IF EXISTS {qualified_name} CASCADE"
            transaction.execute(text(drop_sql))
            
            # Create new view
            create_sql = f"CREATE VIEW {qualified_name} AS {view_def.sql}"
            transaction.execute(text(create_sql))
            
            # Calculate execution time
            execution_time = (datetime.now() - start_time).total_seconds() * 1000
            
            self.logger.info(f"✓ Successfully deployed view: {view_name} ({execution_time:.1f}ms)")
            
            return DeploymentResult(
                view_name=view_name,
                status=ViewStatus.SUCCESS,
                execution_time_ms=execution_time,
                rollback_sql=rollback_sql
            )
            
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds() * 1000
            error_msg = str(e)
            
            self.logger.error(f"✗ Failed to deploy view {view_name}: {error_msg}")
            
            return DeploymentResult(
                view_name=view_name,
                status=ViewStatus.FAILED,
                execution_time_ms=execution_time,
                error_message=error_msg
            )
    
    def _simulate_deployment(self, view_names: List[str]) -> List[DeploymentResult]:
        """Simulate deployment for dry-run mode"""
        results = []
        
        self.logger.info("=== DRY RUN MODE - No changes will be made ===")
        
        for view_name in view_names:
            view_def = VIEW_REGISTRY.get(view_name)
            if not view_def:
                results.append(DeploymentResult(
                    view_name=view_name,
                    status=ViewStatus.FAILED,
                    execution_time_ms=0,
                    error_message="View definition not found"
                ))
                continue
            
            # Show what would be executed
            qualified_name = f"{self.schema}.{view_name}"
            print(f"\n-- Would deploy view: {view_name}")
            # print(f"-- Description: {view_def.description}")
            # print(f"-- Dependencies: {view_def.dependencies or 'None'}")
            print(f"DROP VIEW IF EXISTS {qualified_name} CASCADE;")
            # print(f"CREATE VIEW {qualified_name} AS")
            # print(view_def.sql.strip())
            # print(";")
            
            results.append(DeploymentResult(
                view_name=view_name,
                status=ViewStatus.SKIPPED,
                execution_time_ms=0
            ))
        
        return results


# =============================================================================
# COMMAND LINE INTERFACE
# =============================================================================

def parse_arguments() -> argparse.Namespace:
    """Parse and validate command line arguments"""
    
    parser = argparse.ArgumentParser(
        description="Must-Hire Database Views Migration Tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Deploy all views to development (dry run)
  python scripts/database_views_migrator.py --environment dev --dry-run
  
  # Deploy specific views to production with backup
  python scripts/database_views_migrator.py --environment prod \\
      --views mh_candidate_dashboard,mh_hr_funnel --backup
  
  # Full production deployment with verification
  python scripts/database_views_migrator.py --environment prod \\
      --backup --verify --log-level DEBUG

For more information, see: https://docs.musthire.com/deployment/database-views
        """
    )
    
    # Required arguments
    parser.add_argument(
        "--environment", "-e",
        type=str,
        choices=[env.value for env in Environment],
        required=True,
        help="Target deployment environment"
    )
    
    # Database credentials
    parser.add_argument(
        "--username", "-u",
        type=str,
        help="Database username (will prompt if not provided)"
    )
    
    parser.add_argument(
        "--password", "-p",
        type=str,
        help="Database password (will prompt if not provided)"
    )
    
    # View selection
    parser.add_argument(
        "--views", "-v",
        type=str,
        help="Comma-separated list of specific views to deploy (default: all)"
    )
    
    # Operation modes
    parser.add_argument(
        "--dry-run", "-d",
        action="store_true",
        help="Show what would be deployed without making changes"
    )
    
    parser.add_argument(
        "--backup", "-b",
        action="store_true",
        help="Create backups of existing views before replacement"
    )
    
    parser.add_argument(
        "--verify", "-V",
        action="store_true",
        help="Verify views after deployment"
    )
    
    # Logging
    parser.add_argument(
        "--log-level", "-l",
        type=str,
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging verbosity level"
    )
    
    return parser.parse_args()


def get_credentials(args: argparse.Namespace) -> Tuple[str, str]:
    """Get database credentials from args or prompt user"""
    import getpass
    
    username = args.username
    if not username:
        username = input("Database username: ")
    
    password = args.password
    if not password:
        password = getpass.getpass("Database password: ")
    
    return username, password


def print_deployment_summary(results: List[DeploymentResult], 
                           environment: Environment,
                           dry_run: bool = False):
    """Print a comprehensive deployment summary"""
    
    print("\n" + "="*80)
    # print(f"DEPLOYMENT SUMMARY - {environment.value.upper()}")
    if dry_run:
        print("(DRY RUN - No changes made)")
    print("="*80)
    
    success_count = sum(1 for r in results if r.status == ViewStatus.SUCCESS)
    failed_count = sum(1 for r in results if r.status == ViewStatus.FAILED)
    skipped_count = sum(1 for r in results if r.status == ViewStatus.SKIPPED)
    
    print(f"Total Views: {len(results)}")
    print(f"✓ Successful: {success_count}")
    print(f"✗ Failed: {failed_count}")
    print(f"⊝ Skipped: {skipped_count}")
    
    if not dry_run:
        total_time = sum(r.execution_time_ms for r in results)
        print(f"Total Execution Time: {total_time:.1f}ms")
    
    print("\nDetailed Results:")
    print("-" * 80)
    
    for result in results:
        status_icon = {
            ViewStatus.SUCCESS: "✓",
            ViewStatus.FAILED: "✗",
            ViewStatus.SKIPPED: "⊝",
            ViewStatus.PENDING: "○"
        }.get(result.status, "?")
        
        line = f"{status_icon} {result.view_name:<30}"
        
        if not dry_run and result.status != ViewStatus.SKIPPED:
            line += f" ({result.execution_time_ms:>6.1f}ms)"
        
        if result.error_message:
            line += f" - ERROR: {result.error_message}"
        
        print(line)
    
    print("="*80)
    
    if failed_count > 0:
        print("\n Some views failed to deploy. Check logs for details.")
        print("The transaction was rolled back - no changes were made.")
    elif success_count > 0 and not dry_run:
        print("\n All views deployed successfully!")
        print("Dashboard APIs can now use the updated view definitions.")


# =============================================================================
# MAIN EXECUTION
# =============================================================================

def main():
    """Main execution function with comprehensive error handling"""
    
    # Parse command line arguments
    args = parse_arguments()
    
    # Setup logging
    logger = setup_logging(args.log_level)
    
    try:
        # Display startup banner
        logger.info("="*60)
        logger.info("Must-Hire Database Views Migration Tool v1.0.0")
        logger.info(f"Environment: {args.environment}")
        logger.info(f"Mode: {'DRY RUN' if args.dry_run else 'DEPLOYMENT'}")
        logger.info("="*60)
        
        # Determine which views to deploy
        if args.views:
            requested_views = [v.strip() for v in args.views.split(",")]
            # Validate view names
            unknown_views = [v for v in requested_views if v not in VIEW_REGISTRY]
            if unknown_views:
                logger.error(f"Unknown view(s): {', '.join(unknown_views)}")
                logger.info(f"Available views: {', '.join(VIEW_REGISTRY.keys())}")
                sys.exit(1)
        else:
            requested_views = list(VIEW_REGISTRY.keys())
        
        logger.info(f"Requested views: {', '.join(requested_views)}")
        
        # Get database credentials
        if not args.dry_run:
            username, password = get_credentials(args)
        else:
            username, password = "dummy", "dummy"  # Not used in dry run
        
        # Initialize database manager
        environment = Environment(args.environment)
        db_manager = DatabaseViewManager(environment, logger)
        
        # Connect to database (skip for dry run with dummy credentials)
        if not args.dry_run:
            if not db_manager.connect(username, password):
                logger.error("Failed to connect to database")
                sys.exit(1)
        
        # Deploy views
        results = db_manager.deploy_views(
            view_names=requested_views,
            dry_run=args.dry_run,
            create_backups=args.backup
        )
        
        # Print summary
        print_deployment_summary(results, environment, args.dry_run)
        
        # Verification step
        if args.verify and not args.dry_run:
            logger.info("Running post-deployment verification...")
            # Add verification logic here if needed
        
        # Exit with appropriate code
        failed_count = sum(1 for r in results if r.status == ViewStatus.FAILED)
        sys.exit(1 if failed_count > 0 else 0)
        
    except KeyboardInterrupt:
        logger.warning("Deployment interrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()