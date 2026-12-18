# Scenario Verification Sheet (Scenario -> Screenshot -> Application Log)

| Scenario ID | Executed (Yes/No) | Screenshot filename | Log verified (Yes/No) | Level | Application log entry |
|---|---|---|---|---|---|
| E01 | Yes | Exceptions/E01_DatabaseFailure.png | Yes | ERROR | `2026-12-18 18:29:13,983 \| ERROR    \| support_ticket \| Database operation failed during ticket creation: SQLAlchemyError` |
| E02 | Yes | Exceptions/E02_RetrievalFailure.png | Yes | ERROR | `2026-12-18 18:29:14,017 \| ERROR    \| support_ticket \| Database operation failed during ticket retrieval: SQLAlchemyError` |
| E03 | Yes | Exceptions/E03_UpdateException.png | Yes | ERROR | `2026-12-18 18:29:14,049 \| ERROR    \| support_ticket \| Unexpected application exception during ticket update: RuntimeError` |
| E04 | Yes | Exceptions/E04_DeleteException.png | Yes | ERROR | `2026-12-18 18:29:14,087 \| ERROR    \| support_ticket \| Unexpected application exception during ticket deletion: RuntimeError` |
| E05 | Yes | Exceptions/E05_MockedDependencyException.png | Yes | ERROR | `2026-12-18 18:29:14,111 \| ERROR    \| support_ticket \| Database operation failed during ticket retrieval: SQLAlchemyError` |
| E06 | Yes | Exceptions/E06_SessionFailure.png | Yes | ERROR | `2026-12-18 18:29:14,121 \| ERROR    \| support_ticket \| Unexpected application exception: GET /tickets - RuntimeError: simulated: cannot open database session` |
