// Injected into the reviewed CodeSearch adapter by codesearch_patches.py.
const lrtaDatabases = new WeakMap();

function lrtaTraceClose(message) {
  if (process.env.LRTA_CODESEARCH_TRACE_CLOSE === '1') {
    console.error('[CodeSearch lifecycle] ' + message);
  }
}

function lrtaConnection(database) {
  let databaseState = lrtaDatabases.get(database);
  if (!databaseState) {
    databaseState = {connections: new Set(), closing: false, promise: null};
    lrtaDatabases.set(database, databaseState);
    const closeDatabase = database.close.bind(database);
    database.close = () => {
      if (!databaseState.promise) {
        databaseState.closing = true;
        databaseState.promise = (async () => {
          for (const connection of databaseState.connections) await connection.close();
          lrtaTraceClose('closing database');
          await closeDatabase();
          lrtaTraceClose('database closed');
        })();
      }
      return databaseState.promise;
    };
  }
  if (databaseState.closing) throw new Error('CodeSearch database is closing');
  const connection = new _0x35fa4d.Connection(database);
  databaseState.connections.add(connection);
  const groups = new Set(), pending = new Set();
  let closing = false, closePromise = null;
  const track = promise => {
    pending.add(promise);
    promise.then(() => pending.delete(promise), () => pending.delete(promise));
    return promise;
  };

  function manage(value) {
    // Kuzu's first result owns the native storage of all subsequent results.
    const group = (Array.isArray(value) ? value : [value]).map(result => ({
      result, close: result.close.bind(result), requested: false, readers: 0,
    }));
    groups.add(group);
    const release = () => {
      if (!groups.has(group) || group.some(item => !item.requested || item.readers)) return;
      for (let i = group.length - 1; i >= 0; i--) group[i].close();
      groups.delete(group);
    };
    for (const item of group) {
      const result = item.result;
      result.close = () => { item.requested = true; release(); };
      for (const method of ['getAll', 'getNext', 'getColumnNames', 'getColumnDataTypes']) {
        const read = result[method].bind(result);
        result[method] = (...args) => {
          // An in-flight getAll must be allowed to finish its nested getNext calls.
          if (result._isClosed || (item.requested && !item.readers)) {
            return Promise.reject(new Error('CodeSearch query result is closed'));
          }
          item.readers++;
          return track((async () => {
            try { return await read(...args); }
            finally {
              item.readers--;
              if (method === 'getAll') item.requested = true;
              release();
            }
          })());
        };
      }
    }
    return value;
  }

  for (const method of ['query', 'execute']) {
    const query = connection[method].bind(connection);
    connection[method] = (...args) => {
      if (closing || databaseState.closing) {
        return Promise.reject(new Error('CodeSearch connection is closing'));
      }
      return track((async () => manage(await query(...args)))());
    };
  }
  const closeConnection = connection.close.bind(connection);
  connection.close = () => {
    if (!closePromise) {
      closing = true;
      closePromise = (async () => {
        while (pending.size) await Promise.allSettled([...pending]);
        lrtaTraceClose('releasing ' + groups.size + ' result groups');
        for (const group of groups) {
          for (const item of group) item.result.close();
        }
        lrtaTraceClose('closing connection');
        await closeConnection();
        databaseState.connections.delete(connection);
        lrtaTraceClose('connection closed');
      })();
    }
    return closePromise;
  };
  return connection;
}
