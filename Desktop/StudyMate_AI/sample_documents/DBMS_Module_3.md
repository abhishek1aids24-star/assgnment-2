# DBMS Module 3 — Relational Model and Keys

## Primary Keys
A primary key is an attribute, or a minimal set of attributes, that uniquely identifies each row in a relation. A primary key must be unique and cannot contain NULL values. A table has one primary key constraint, although the key can consist of more than one column (a composite primary key).

## Candidate Keys
A candidate key is a minimal set of attributes that uniquely identifies a tuple. One candidate key is selected as the primary key; the remaining candidate keys are alternate keys. A candidate key must be unique and minimal.

## Foreign Keys
A foreign key is an attribute or combination of attributes in one relation that refers to a candidate key (commonly the primary key) in another relation. Foreign-key constraints help maintain referential integrity. A foreign-key value may be NULL when the relationship is optional and the schema permits it.

## Super Keys
A super key is any set of one or more attributes that uniquely identifies a tuple. A candidate key is a minimal super key; a super key may contain extra attributes.

## Composite Keys
A composite key uses two or more attributes together to uniquely identify a row. Each component alone may not be unique, but the combination is unique.
