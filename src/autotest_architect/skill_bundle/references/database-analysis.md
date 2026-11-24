# Database analysis

Source: `src/autotest_architect/discovery/database_discovery.py`

## Sources
- SQL DDL: `CREATE TABLE` with columns, types, `NOT NULL`, `PRIMARY KEY` (inline or table-level), `UNIQUE`,
  `REFERENCES` and table-level `FOREIGN KEY`, `DEFAULT`, and `CHECK (col IN (...))`.
- SQLAlchemy: `__tablename__`, `Column(...)` and `mapped_column(...)` with `primary_key`, `nullable`, `unique`,
  `ForeignKey`.
- Django models: field types, `max_length`, `null`, `unique`, `primary_key`, `ForeignKey`, `db_table`.
  An implicit `id` is shown as an implicit AutoField.
- Prisma: `model` blocks with `@id`, `@unique`, `@relation(fields: [...])`, and `@@unique`.
- JPA: `@Entity`, `@Table(name)`, `@Id`, `@Column(nullable, unique, length)`, `@JoinColumn`.
- EF Core: `DbSet<T>` in the context (collected across the whole repository), property `[Key]`, `[Required]`,
  `[MaxLength]`.
- Mongoose: `new Schema({...})` field names, `required`, `unique`.

## Module assignment
- Entities from an ORM package belong to the package folder: `sales/models.py` makes an entity of module `sales`.
- SQL tables belong to the module of their name (`employee_leaves` -> employee / leave).
- An ORM class and a SQL table with the same resource identity (`Order` and `orders`) are one entity. The richer
  description is kept.

## What the workbook says about a table
Primary key, foreign keys, unique columns and not-null columns are listed. Constraint tests are generated only for
constraints that exist. A table with no constraints is marked Not Applicable for constraint tests, with the reason.

## Known limits
- Migrations are not replayed; the current definition in source is used.
- Views, stored procedures and triggers are not analysed.
- Database connections and credentials are never read. Connection strings are reported only as masked secrets.

## Naming and merging
- JPA: a class without `@Table` uses Spring Boot's default name in snake case (`SalesOrderItem` -> `sales_order_item`);
  fields become snake-case columns; `@Transient`, collections and `@OneToMany` are not columns; `@ManyToOne` gives a
  foreign key to the referenced class's table. Kotlin `data class` entities are read from their constructor.
- SQL: constraints added later with `ALTER TABLE ... ADD CONSTRAINT/UNIQUE/PRIMARY KEY` are read.
- One table described by a class and by SQL (`Category` and `categories`) is one table: constraints are merged, the
  class name and the SQL table name are kept. Different tables that share words (`purchase_orders`,
  `purchase_order_items`) stay apart.
