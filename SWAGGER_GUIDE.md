# Swagger UI Demonstration Guide (http://127.0.0.1:8000/docs)

Start: `python seed_admin.py` then `uvicorn main:app --reload`. Delete `logs/application.log` first for a clean log.
Take one screenshot per step showing **endpoint + method, request JSON, response body and status code**.
Swagger and the browser keep the `session` cookie automatically (same origin). To switch between user and admin use
`POST /logout` then log in as the other account (or use a private window for the second account).
If the cookie is not retained, check DevTools → Network → Set-Cookie/Cookie headers and document it.

## Positive (save in Swagger_Screenshots/Positive)
| ID | Call | Body |
|---|---|---|
| P01 | POST /register | `{"name":"Asha Rao","email":"asha@example.com","password":"Support@123"}` → 201 |
| P02 | POST /login | `{"email":"asha@example.com","password":"Support@123"}` → 200 |
| P03 | GET /dashboard | 200 |
| P04 | POST /tickets | `{"title":"Unable to access email","description":"The email application displays an access error.","category":"Technical","priority":"Medium"}` → 201 |
| P05 | GET /tickets | 200 |
| P06 | GET /tickets/{id} | 200 |
| P07 | PUT /tickets/{id} | `{"title":"Unable to access email","description":"The issue still occurs after restarting.","category":"Technical","priority":"High"}` |
| P08 | PATCH /tickets/{id} | `{"priority":"Low"}` |
| P09 | DELETE /tickets/{id} | 200 (create another ticket first if needed) |
| P10 | POST /logout | 200 |
| P11 | POST /login (admin) | `{"email":"<ADMIN_EMAIL>","password":"<ADMIN_PASSWORD>"}` |
| P12 | GET /admin/dashboard | 200 |
| P13 | GET /admin/users | 200 |
| P14 | GET /admin/tickets | 200 |
| P15 | PATCH /admin/tickets/{id} | `{"status":"In Progress"}` |
| P16 | PATCH /admin/tickets/{id} | `{"priority":"High"}` |
| P17 | DELETE /tickets/{id} (as admin) | 200 |

## Negative (save in Swagger_Screenshots/Negative)
| ID | Call | Body / action | Expected |
|---|---|---|---|
| N01 | POST /register | `{"name":"Asha","email":"asha.example.com","password":"Support@123"}` | 422 |
| N02 | POST /register | same email as P01 | 409 |
| N03 | POST /register | `{"email":"x@example.com","password":"Support@123"}` | 422 |
| N04 | POST /login | `{"email":"asha@example.com","password":"WrongPassword"}` | 401 |
| N05 | POST /login | `{"email":"unknown@example.com","password":"Support@123"}` | 401 |
| N06 | GET /dashboard | not logged in (after logout) | 401 |
| N07 | GET /admin/dashboard | logged in as normal user | 403 |
| N08 | GET /tickets/{id} | ticket owned by another user (register 2nd user) | 403 |
| N09 | POST /tickets | body without `title` | 422 |
| N10 | POST /tickets | `"description": ""` | 422 |
| N11 | POST /tickets | `"priority": "Urgent"` | 422 |
| N12 | GET /tickets/9999 | | 404 |
| N13 | PUT /tickets/9999 | valid body | 404 |
| N14 | DELETE /tickets/9999 | | 404 |
| N15 | PUT /tickets/{id} | `"category": "Accounts"` | 422 |
| N16 | GET /tickets | after POST /logout | 401 |
| N17 | PATCH /admin/tickets/{id} | `{"status":"Closed"}` as normal user | 403 |
| N18 | POST /register | add `"role":"admin"` | 201 with `"role":"user"` |

## Exceptions (save in Swagger_Screenshots/Exceptions)
E01–E06 are controlled failure simulations (never corrupt the real DB):
`python run_scenarios.py --exceptions-only` (or `python -m pytest tests/test_mocking.py -v`). Screenshot the terminal output
and the matching ERROR lines in `logs/application.log`.
