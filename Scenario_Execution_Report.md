# Scenario Execution Report

| ID | Scenario | Expected HTTP | Actual HTTP | Result | Response (truncated) |
|---|---|---|---|---|---|
| E01 | Database operation fails during ticket creation (controlled patch) | 500 | 500 | PASS | `{"detail":"An unexpected error occurred"}` |
| E02 | Database operation fails during ticket retrieval (controlled patch) | 500 | 500 | PASS | `{"detail":"An unexpected error occurred"}` |
| E03 | Unexpected exception during ticket update (controlled patch) | 500 | 500 | PASS | `{"detail":"An unexpected error occurred"}` |
| E04 | Unexpected exception during ticket deletion (controlled patch) | 500 | 500 | PASS | `{"detail":"An unexpected error occurred"}` |
| E05 | Mocked dependency (MagicMock) raises an exception | 500 | 500 | PASS | `{"detail":"An unexpected error occurred"}` |
| E06 | Database session/dependency fails (controlled override) | 500 | 500 | PASS | `{"detail":"An unexpected error occurred"}` |
