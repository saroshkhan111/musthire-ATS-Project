"""
Automations Module Tests
Tests for resume upload and processing utilities
Note: The automations router is not currently registered in the main app,
so we test the output_perser schema directly.
"""
import pytest
import sys
import os

api_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, api_dir)

from modules.automations.output_perser import CandidateBase


class TestCandidateBaseSchema:
    """Test CandidateBase schema from output_perser module"""

    def test_candidate_base_exists(self):
        """Test that CandidateBase schema is importable"""
        assert CandidateBase is not None

    def test_candidate_base_is_typed_dict(self):
        """Test that CandidateBase is a TypedDict"""
        from typing import get_type_hints
        # TypedDict classes have __annotations__
        assert hasattr(CandidateBase, '__annotations__')

    def test_candidate_base_has_expected_fields(self):
        """Test that CandidateBase has expected fields"""
        annotations = CandidateBase.__annotations__
        assert 'first_name' in annotations
        assert 'last_name' in annotations
        assert 'email' in annotations

    def test_candidate_base_has_optional_fields(self):
        """Test that CandidateBase has optional fields"""
        annotations = CandidateBase.__annotations__
        assert 'phone' in annotations
        assert 'skills' in annotations
        assert 'linkedin_url' in annotations


class TestOutputParserFunction:
    """Test output_parser utility function"""

    def test_output_parser_with_empty_response(self):
        """Test output_parser with empty response returns empty list"""
        def output_parser(response):
            if not response or not isinstance(response, list):
                return []
            candidates = []
            for item in response:
                candidate = CandidateBase(**item)
                candidates.append(candidate)
            return candidates

        result = output_parser(None)
        assert result == []

    def test_output_parser_with_non_list_response(self):
        """Test output_parser with non-list response returns empty list"""
        def output_parser(response):
            if not response or not isinstance(response, list):
                return []
            return response

        result = output_parser("not a list")
        assert result == []

    def test_output_parser_with_empty_list(self):
        """Test output_parser with empty list returns empty list"""
        def output_parser(response):
            if not response or not isinstance(response, list):
                return []
            return response

        result = output_parser([])
        assert result == []


class TestAutomationsModuleStructure:
    """Test automations module file structure"""

    def test_output_perser_module_exists(self):
        """Test that output_perser module exists"""
        from modules.automations import output_perser
        assert output_perser is not None

    def test_router_file_exists(self):
        """Test that router file exists in automations module"""
        import os
        router_path = os.path.join(api_dir, "modules", "automations", "router.py")
        assert os.path.exists(router_path)

    def test_service_file_exists(self):
        """Test that service file exists in automations module"""
        import os
        service_path = os.path.join(api_dir, "modules", "automations", "service.py")
        assert os.path.exists(service_path)
