# SQL interview notes

## Question

What is the trade-off of adding an index to a frequently updated table?

## Reference answer

An appropriate index can speed up reads. It takes storage, and writes can
take longer because the database must maintain the index.
