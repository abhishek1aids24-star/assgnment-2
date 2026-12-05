# DBMS Module 5 — Transactions and Recovery

## Transaction
A transaction is a logical unit of database work. It may contain one or more read or write operations and should complete as a single unit.

## ACID Properties
Atomicity means all operations in a transaction happen or none of them happen. Consistency means a committed transaction preserves database constraints. Isolation means concurrent transactions should not interfere in ways that violate the isolation level. Durability means committed changes survive failures.

## COMMIT and ROLLBACK
COMMIT makes the current transaction's changes permanent. ROLLBACK cancels uncommitted changes in the current transaction, subject to database and transaction semantics.

## Concurrency Control
Concurrency control coordinates simultaneous transactions while preserving required isolation. Locks and timestamp-based methods are common approaches. A deadlock can occur when transactions wait indefinitely for resources held by one another; systems may detect and resolve deadlocks by aborting a transaction.

## Recovery
Database recovery restores the database to a consistent state after a failure. Logging and checkpoints are common recovery mechanisms. Write-ahead logging requires relevant log records to be made durable before modified data pages are written to persistent storage.
