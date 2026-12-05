# DBMS Module 4 — SQL and Relational Operations

## SELECT Statement
The SELECT statement retrieves rows and columns from one or more tables. A WHERE clause filters rows according to a condition. ORDER BY sorts the result, while GROUP BY forms groups for aggregate calculations.

## Aggregate Functions
COUNT returns the number of rows or non-NULL values depending on its argument. SUM adds numeric values. AVG calculates the average of non-NULL numeric values. MIN and MAX return the smallest and largest values.

## Joins
An INNER JOIN returns rows with matching values in both joined tables. A LEFT OUTER JOIN returns all rows from the left table and matching rows from the right table; unmatched right-side columns are NULL. A CROSS JOIN returns the Cartesian product of its input tables.

## GROUP BY and HAVING
GROUP BY creates groups of rows that share values in specified columns. HAVING filters groups after aggregate calculations. WHERE filters individual rows before grouping.

## SQL Injection and Parameterized Queries
SQL injection occurs when untrusted input is concatenated into an SQL command and changes the command's meaning. Parameterized queries keep SQL code separate from user-supplied values. Prepared statements are a primary defense. Input validation is useful but does not replace parameterization.
