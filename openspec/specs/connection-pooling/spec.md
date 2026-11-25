# connection-pooling Specification

## Purpose

Defines the thread-safe connection-pooling mechanism in `ExasolConnectionManager`. Covers pool key generation, per-credential pool sizing, connection acquisition and release, lazy binding for unbound threads, and safe pool cleanup.
## Requirements
### Requirement: Global Connection Pool with Locking

The adapter SHALL maintain a global connection pool with thread-safe locking that caches multiple database connections per unique credential set to reduce connection overhead. The pool SHALL store up to the effective pool size connections per credentials key, where the effective pool size is determined by `credentials.pool_size` if set, or `profile.threads` otherwise.

#### Scenario: Pool storage initialization
- **GIVEN** an `ExasolConnectionManager` class
- **WHEN** accessed from any thread
- **THEN** a class-level pool dictionary SHALL be available via `_get_pool()`
- **AND** the pool SHALL be typed as `dict[str, list[ExaConnection]]`
- **AND** a class-level `threading.Lock` SHALL protect pool access

#### Scenario: Pool key generation
- **GIVEN** an `ExasolCredentials` instance
- **WHEN** `_get_pool_key(credentials)` is called
- **THEN** it SHALL return a consistent hash over the fields that shape a live handle: the authentication identity, `dsn`, `database`, the timeouts, `compression`, `encryption`, `validate_server_certificate`, `protocol_version`, `row_separator` and `timestamp_format`
- **AND** `schema` SHALL NOT be part of the key, because dbt fully qualifies every relation and the manager never relies on the session's current schema

#### Scenario: Credentials differing only by schema share a pool entry
- **GIVEN** two `ExasolCredentials` instances with identical `dsn`, `user`, `database` and session settings but different `schema`
- **WHEN** `_get_pool_key()` is called on each
- **THEN** both calls SHALL return the same key
- **AND** a run that touches many throwaway schemas SHALL NOT grow the pool per schema

#### Scenario: Same credentials produce same key
- **GIVEN** two `ExasolCredentials` instances with identical `dsn`, `user`, `database`, `schema`, and session settings
- **WHEN** `_get_pool_key()` is called on each
- **THEN** both calls SHALL return the same key

### Requirement: Thread-Safe Connection Reuse

The adapter SHALL reuse valid pooled connections instead of creating new ones when `open()` is called, using locking to ensure thread safety. When multiple connections are pooled for the same credentials, the most recently returned connection SHALL be reused first (LIFO order).

#### Scenario: Reuse valid pooled connection
- **GIVEN** one or more valid connections exist in the pool list for the credential key
- **WHEN** `open()` is called with matching credentials
- **THEN** the pool lock SHALL be acquired
- **AND** the most recently returned connection SHALL be popped from the pool list
- **AND** the lock SHALL be released
- **AND** no new connection SHALL be created

#### Scenario: Create new connection when pool empty
- **GIVEN** no connection exists in the pool for the credential key
- **WHEN** `open()` is called
- **THEN** a new connection SHALL be created
- **AND** no lock contention SHALL occur during connection creation

#### Scenario: Replace invalid pooled connection
- **GIVEN** only invalid (closed) connections exist in the pool for the credential key
- **WHEN** `open()` is called with matching credentials
- **THEN** the invalid connections SHALL be closed and removed from the pool
- **AND** a new connection SHALL be created

#### Scenario: Replace invalid pooled connection above valid connection
- **GIVEN** an invalid connection sits on top of a valid connection in the pool list for the credential key
- **WHEN** `open()` is called with matching credentials
- **THEN** the invalid connection SHALL be closed and removed from the pool
- **AND** the older valid connection SHALL be popped and reused
- **AND** no new connection SHALL be created

#### Scenario: Concurrent pool access
- **GIVEN** multiple threads accessing the pool simultaneously
- **WHEN** they attempt to checkout or return connections
- **THEN** the lock SHALL serialize access
- **AND** no race conditions SHALL occur

### Requirement: Connection Validation

The adapter SHALL validate pooled connections before reuse by executing `SELECT 1`.

#### Scenario: Valid connection passes validation
- **GIVEN** a pooled connection that can execute queries
- **WHEN** `_is_connection_valid(conn)` is called
- **THEN** it SHALL return `True`

#### Scenario: Closed connection fails validation
- **GIVEN** a pooled connection with `is_closed` attribute set to `True`
- **WHEN** `_is_connection_valid(conn)` is called
- **THEN** it SHALL return `False`

#### Scenario: Connection with network error fails validation
- **GIVEN** a pooled connection that raises an exception on `execute()`
- **WHEN** `_is_connection_valid(conn)` is called
- **THEN** it SHALL return `False`

### Requirement: Thread-Safe Connection Return

The adapter SHALL return connections to the pool when `_close_handle()` is called, up to the effective pool size limit. Connections that exceed the pool capacity or are invalid SHALL be closed immediately to prevent session leaks.

#### Scenario: Close handle returns connection to pool when capacity available
- **GIVEN** a valid connection and the pool list for its credentials has fewer than the effective pool size entries
- **WHEN** `_close_handle(connection)` is called
- **THEN** the connection SHALL be appended to the pool list
- **AND** the underlying pyexasol connection SHALL NOT be closed

#### Scenario: Close handle closes connection when pool is at capacity
- **GIVEN** a valid connection and the pool list for its credentials already has the effective pool size entries
- **WHEN** `_close_handle(connection)` is called
- **THEN** the connection SHALL be closed immediately
- **AND** it SHALL NOT be added to the pool

#### Scenario: Close handle closes invalid connection
- **GIVEN** a connection that fails validation
- **WHEN** `_close_handle(connection)` is called
- **THEN** the connection SHALL be closed immediately
- **AND** it SHALL NOT be added to the pool

#### Scenario: Close handle tolerates close failure
- **GIVEN** a connection that cannot be pooled and whose `close()` raises an exception
- **WHEN** `_close_handle(connection)` is called
- **THEN** the exception SHALL be caught and logged
- **AND** no exception SHALL propagate to the caller

### Requirement: Pool Initialization

The adapter SHALL provide an `initialize_pool(credentials, size)` method to pre-warm the pool with N distinct connections using the list-based pool structure, without utilizing standard connection checkout which could inadvertently reuse handles.

#### Scenario: Initialize pool with specified size
- **GIVEN** valid credentials and a pool size of N
- **WHEN** `initialize_pool(credentials, size=N)` is called
- **THEN** up to N distinct connections SHALL be created and stored in the pool list
- **AND** the pool lock SHALL be used when adding connections
- **AND** standard connection checkout (`open`) SHALL be bypassed to guarantee newly allocated handles

#### Scenario: Initialize pool with size zero
- **GIVEN** valid credentials and a pool size of 0
- **WHEN** `initialize_pool(credentials, size=0)` is called
- **THEN** no connection SHALL be created
- **AND** no connection SHALL be left open

### Requirement: Parallel Test Pre-warm Budget

The functional test suite SHALL treat `DBT_CONN_POOL_SIZE` as a total pre-warm budget for the whole test run, not as a per-worker size, because every pytest-xdist worker runs its own process with its own adapter pool and pre-warming the configured size in each worker multiplies the number of sessions by the worker count. The suite SHALL split the budget across the workers, SHALL keep the sum of all worker shares at or below 128 sessions, and SHALL report the effective per-worker share in the test log.

#### Scenario: Budget is split across xdist workers
- **GIVEN** `DBT_CONN_POOL_SIZE` is set to "32"
- **AND** pytest-xdist runs 8 workers
- **WHEN** the functional suite pre-warms the pool
- **THEN** the workers' shares SHALL sum to 32
- **AND** each of the first eight workers SHALL pre-warm 4 connections

#### Scenario: Remainder goes to the lowest worker indices
- **GIVEN** `DBT_CONN_POOL_SIZE` is set to "20"
- **AND** pytest-xdist runs 8 workers
- **WHEN** the functional suite pre-warms the pool
- **THEN** workers 0 to 3 SHALL pre-warm 3 connections each
- **AND** workers 4 to 7 SHALL pre-warm 2 connections each

#### Scenario: Budget smaller than the worker count
- **GIVEN** `DBT_CONN_POOL_SIZE` is set to "5"
- **AND** pytest-xdist runs 8 workers
- **WHEN** the functional suite pre-warms the pool
- **THEN** workers 0 to 4 SHALL pre-warm 1 connection each
- **AND** workers 5 to 7 SHALL pre-warm nothing
- **AND** those workers SHALL still acquire connections on demand during the tests

#### Scenario: Total budget is clamped to a safe ceiling
- **GIVEN** `DBT_CONN_POOL_SIZE` is set above 128
- **WHEN** the functional suite reads the budget
- **THEN** the total budget SHALL be clamped to 128
- **AND** a warning SHALL be printed
- **AND** the pre-warmed sessions of all workers together SHALL stay below the database session cap

#### Scenario: Pre-warm can be disabled
- **GIVEN** `DBT_CONN_POOL_SIZE` is set to "0" or a negative value
- **WHEN** the functional suite pre-warms the pool
- **THEN** no connection SHALL be pre-warmed

#### Scenario: Unusable budget value falls back to the default
- **GIVEN** `DBT_CONN_POOL_SIZE` is set to a non-integer value
- **WHEN** the functional suite reads the budget
- **THEN** it SHALL use the default of 5
- **AND** a warning SHALL be printed instead of raising an error

#### Scenario: Serial runs use the whole budget
- **GIVEN** pytest-xdist is not in use
- **WHEN** the functional suite pre-warms the pool
- **THEN** the single process SHALL pre-warm the whole budget

### Requirement: Test Environment File Precedence

The test session SHALL load the repository `.env` file and SHALL print a diagnostic for every `.env` entry that an already-exported environment variable overrides with a different value. The exported value SHALL remain authoritative, because `python-dotenv` does not override existing variables. Entries whose exported value equals the file value, and entries without a value in the file, SHALL NOT produce a diagnostic. The diagnostic SHALL name the key, SHALL redact the value of a key that marks a credential (`PASS`, `SECRET`, `TOKEN`, `KEY` or `CREDENTIAL` in the key), and SHALL be printed by the controller process only, not repeated by each pytest-xdist worker.

#### Scenario: Shadowed value is reported
- **GIVEN** `.env` contains `DBT_CONN_POOL_SIZE=32`
- **AND** the process environment exports `DBT_CONN_POOL_SIZE=20`
- **WHEN** the test session loads `.env`
- **THEN** a warning SHALL name the key, the ignored file value, and the exported value
- **AND** the effective pool budget SHALL be 20

#### Scenario: Matching value is silent
- **GIVEN** `.env` and the process environment both set `DBT_CONN_POOL_SIZE=32`
- **WHEN** the test session loads `.env`
- **THEN** no warning SHALL be printed

#### Scenario: Credential values are redacted
- **GIVEN** `.env` contains a password that differs from the exported `DBT_PASS`
- **WHEN** the test session loads `.env`
- **THEN** the warning SHALL name `DBT_PASS`
- **AND** neither the file value nor the exported value SHALL appear in the output

### Requirement: Thread-Safe Pool Cleanup

The adapter SHALL provide a `cleanup_pool()` method to close all pooled connections across all pool lists with thread-safe locking.

#### Scenario: Cleanup closes all pooled connections
- **GIVEN** multiple connections exist across one or more pool lists
- **WHEN** `cleanup_pool()` is called
- **THEN** the pool lock SHALL be acquired
- **AND** all connections in all pool lists SHALL be closed
- **AND** the pool SHALL be empty
- **AND** the lock SHALL be released

#### Scenario: Cleanup handles already-closed connections
- **GIVEN** a pooled connection that is already closed
- **WHEN** `cleanup_pool()` is called
- **THEN** it SHALL NOT raise an exception
- **AND** the connection SHALL be removed from the pool

### Requirement: Process Exit Cleanup

The adapter SHALL register an `atexit` handler to close all pooled connections when the Python process exits. The handler SHALL be registered exactly once, on the first call to `open()`. A class-level lock SHALL protect the registration check to ensure a single registration event even under concurrent execution.

#### Scenario: atexit handler registered on first open
- **GIVEN** the `ExasolConnectionManager` has not yet opened any connection
- **WHEN** `open()` is called for the first time
- **THEN** an `atexit` handler SHALL be registered that calls `cleanup_pool()`
- **AND** subsequent calls to `open()` SHALL NOT register additional handlers
- **AND** concurrent first calls to `open()` SHALL strictly register exactly once

#### Scenario: Pooled connections closed on process exit
- **GIVEN** connections exist in the pool when the Python process exits
- **WHEN** the `atexit` handler runs
- **THEN** all pooled connections SHALL be closed
- **AND** the pool SHALL be empty

### Requirement: Connection Leak Prevention

The adapter SHALL guarantee that every database connection is either returned to the pool or explicitly closed. No connection SHALL be silently dropped without calling `close()`.

#### Scenario: No leaks during multi-thread open/close cycles
- **GIVEN** N threads each opening and closing connections over multiple model execution cycles
- **WHEN** all cycles complete
- **THEN** the number of open connections SHALL equal the number of connections in the pool
- **AND** all other connections SHALL have been explicitly closed

#### Scenario: No leaks when pool is at capacity
- **GIVEN** the pool is at the effective pool size limit
- **WHEN** additional connections are returned via `_close_handle()`
- **THEN** each excess connection SHALL be explicitly closed
- **AND** no connection handle SHALL be dropped without `close()` being called

#### Scenario: Invalid connections closed during checkout
- **GIVEN** invalid connections exist in the pool list
- **WHEN** `_try_get_pooled_connection()` encounters them during checkout
- **THEN** each invalid connection SHALL be closed
- **AND** it SHALL be removed from the pool list

### Requirement: Pool Size Configuration

The adapter SHALL support an optional `pool_size` parameter in `ExasolCredentials` to control the maximum number of connections pooled per unique credentials key. When `pool_size` is not set, the effective pool size SHALL default to the value of `profile.threads`. The connection manager SHALL resolve the effective pool size during initialization and store it as a class-level dictionary mapping credential keys to capacities. Classmethods SHALL resolve capacity by checking this mapping and falling back to `credentials.pool_size` or 1.

#### Scenario: Default pool size matches threads
- **GIVEN** an `ExasolCredentials` instance with no explicit `pool_size`
- **AND** the dbt profile has `threads: 4`
- **WHEN** the `ExasolConnectionManager` is initialized
- **THEN** the effective pool size SHALL be 4

#### Scenario: Default pool size with custom threads
- **GIVEN** an `ExasolCredentials` instance with no explicit `pool_size`
- **AND** the dbt profile has `threads: 8`
- **WHEN** the `ExasolConnectionManager` is initialized
- **THEN** the effective pool size SHALL be 8

#### Scenario: Explicit pool_size overrides threads
- **GIVEN** a `profiles.yml` with `pool_size: 2` and `threads: 8`
- **WHEN** the `ExasolConnectionManager` is initialized
- **THEN** the effective pool size SHALL be 2

#### Scenario: Pool size limits pooled connections
- **GIVEN** the effective pool size is N
- **WHEN** more than N connections are returned via `_close_handle()`
- **THEN** only N connections SHALL be retained in the pool
- **AND** excess connections SHALL be closed immediately

### Requirement: On-Demand Thread Connection Acquisition

The adapter SHALL acquire a pooled connection on demand for the current thread when an adapter operation is issued on a thread that has no bound connection, instead of raising `InvalidConnectionError`. This restores the implicit contract — satisfied by non-pooled adapters — that a thread can always reach a connection, so callers (including upstream `dbt-tests-adapter` classes) may invoke adapter metadata methods without an explicit `connection_named(...)` block.

The lazily acquired connection SHALL be bound into the thread's connection registry so that the existing release / cleanup paths return it to the pool, and SHALL NOT bypass the pool, change the pool key, or leak database sessions.

#### Scenario: Metadata call on a thread with no bound connection succeeds
- **GIVEN** a thread that is not inside a `connection_named(...)` block and has no bound connection
- **WHEN** an adapter metadata method such as `list_relations` (which internally reaches `get_thread_connection()`) is called
- **THEN** the connection manager SHALL acquire a connection from the pool for that thread
- **AND** the call SHALL complete successfully
- **AND** no `InvalidConnectionError` SHALL be raised

#### Scenario: Lazily acquired connection is returned to the pool
- **GIVEN** a connection was acquired on demand for a thread with no prior binding
- **WHEN** the connection is released (via `release`) or the pool is cleaned up (via `cleanup_pool`)
- **THEN** the connection handle SHALL be returned to the pool or closed per the existing pool-capacity rules
- **AND** repeated thread-unbound metadata calls SHALL NOT cause the number of open database sessions to grow unbounded

#### Scenario: Existing bound connection is reused, not replaced
- **GIVEN** a thread that already has a bound, open connection (e.g. inside a `connection_named(...)` block)
- **WHEN** an adapter operation issues a query on that thread
- **THEN** the existing bound connection SHALL be reused
- **AND** no additional connection SHALL be acquired for that thread

