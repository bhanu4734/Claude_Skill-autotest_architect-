# Module documentation

Source: `src/autotest_architect/documentation/module_documentation.py`. Generated only when the user answers yes.

Each module and each submodule gets these parts, in this order:

1. Module name and Module ID (the ID is stable for a given repository)
2. Module overview: counts and layers, with the processing status
3. Business purpose: quoted from documentation that mentions the module, with its file. Otherwise "Not evidenced".
4. Main functionalities: discovered features
5. Screens and navigation
6. Forms and input fields
7. Field validations: required, length, range and pattern constraints
8. User actions and operations
9. Frontend components and files
10. Backend controllers and services, with endpoints
11. Related APIs: method, path, authentication, roles, and client call sites
12. Database entities and relationships: primary and foreign keys
13. Business rules, with their source lines
14. Dependencies on other modules
15. Operational workflows: states and transitions
16. Permissions and access control
17. Error handling: exception rules and HTTP error literals in the module's files
18. Important testing considerations: mandatory fields, unauthenticated endpoints, lifecycle, uniqueness, open questions
19. Source references

Each record also lists its **evidence gaps**: the parts with no repository evidence. A gap is written as
"Not evidenced in repository", never as an invented description.

When explanations are not requested, the Module Explanations sheet says so for every module. It never implies that
explanations were completed.
