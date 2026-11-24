# Module documentation

Sources: `src/autotest_architect/documentation/module_documentation.py`, `reporting/plain_language.py`.
Detailed explanations are generated only when the user answers yes.

## Plain-language summary (always)
Every module gets, in the workbook's Explanations sheet (Section A), the HTML report's Modules tab and the Word document:
- **Name:** when every path of an area uses the same longer name (`/low-stock`), that name is shown ("Low stock").
- **Purpose:** built from the area's own endpoints ("Lists categories; creates a category; ... 5 endpoints"). A screen-only
  area says which requests its screens send to other areas. A README paragraph is never repeated as an area purpose.
- **Each endpoint in one sentence:** what it does ("Signs a user in", "Reads one product by barcode"), the tables it
  reads or writes, and who may call it ("Login needed, role ADMIN or STAFF", "Public: no login is needed", or
  "Login rule not found in the code").
- **Called from:** the screens that call the endpoint, or the service file when no screen is found.

## Detailed explanation (when requested)
Each module and each submodule gets these sections, in this order:

1. Module overview: counts and layers, with the processing status
2. Business purpose: a documentation line that names this module, with its file. A line that names two or more
   other modules describes the whole application and is not used. Otherwise "Not evidenced".
3. Main functionalities
4. Screens and navigation
5. Forms and input fields
6. Field validations
7. User actions and operations
8. Frontend components
9. Backend controllers and services
10. Related APIs: method, path, authentication, roles, and client call sites
11. Database entities and relationships
12. Business rules, with their source lines
13. Dependencies on other modules
14. Operational workflows
15. Permissions and access control
16. Error handling
17. Important testing considerations
18. Source references

Each record also lists its **evidence gaps**. A gap is written as "Not evidenced in repository", never as an invented
description. When explanations are not requested, the Explanations sheet says so.
