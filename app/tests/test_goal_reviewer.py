from unittest.mock import MagicMock, patch

import pytest

from app.services.goal_reviewer import generate_review


@patch("app.services.goal_reviewer.client.responses.parse")
def test_review_output_parsed_none_raises_value_error(mock_parse):
    mock_response = MagicMock()
    mock_response.output_parsed = None
    mock_parse.return_value = mock_response

    with pytest.raises(ValueError, match="Failed to parse goal review response"):
        generate_review({"goal": {"goal": "Build a project"}})
