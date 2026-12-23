# concurrent.interpreters Module Complexity

The `concurrent.interpreters` module, new in Python 3.14, runs code in isolated interpreters
inside the current process, each with its own modules and its own GIL. Objects are not shared: a
value that crosses into an interpreter, or through one of the module's queues, arrives as a copy,
and a value the fast path cannot copy is pickled. Queues themselves and `memoryview` buffers are
the exceptions, crossing as handles to the same underlying data. So the costs are creating an
interpreter, which is large, and moving data, which is linear in what moves.

`i` is live interpreters, `q` is live queues, `s` is the size of the data one call moves across -
the bytes or characters of shareable values, or the pickled size of anything else - `k` is names
passed to `prepare_main()`, `p` is the length of source passed to `exec()`, and `m` is the objects
an interpreter holds when it is destroyed. A call that reaches an interpreter or a queue itself,
rather than what its Python object stores, first finds it by id in a list the process keeps, newest
first: O(1) for the newest, O(i) or O(q) for the oldest. Each queue or interpreter that crosses,
alone or inside a pickled value, is looked up again, adding O(q) or O(i) to the calls that carry
it. The bounds are for calls made from the main interpreter, and exclude the work of the code or
callable run inside the interpreter.

`v` is the memory mappings in the process, the lines of `/proc/self/maps`. On Linux with glibc,
every call that enters an interpreter from the main thread - `create()`, `close()`,
`prepare_main()`, `exec()`, `call()`, and dropping the last reference to an open interpreter - also
scans that list, so a process with more mappings pays more for each one. The same calls from any
other thread do not, and on other platforms `v` drops out of the bounds below.

## Complexity Reference

### Module Functions

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `interpreters.create()` | O(v) | O(1) | Large, far above a small `call()`: a fresh interpreter initialises its own `sys`, builtins and import system, so reuse interpreters |
| `interpreters.list_all()` | O(i) | O(i) | One `Interpreter` per live interpreter, the main one included |
| `interpreters.get_current()`, `interpreters.get_main()` | O(1) | O(1) | |
| `interpreters.is_shareable(obj)` | O(1) | O(1) | Checks the outer type only: a tuple holding a list passes, and sending it still raises `NotShareableError` |
| `interpreters.create_queue(maxsize=0, *, unbounditems=UNBOUND)` | O(1) | O(1) | `maxsize=0` is unbounded |

### Interpreter

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `Interpreter.id`, `Interpreter.whence` | O(1) | O(1) | Stored id; `whence` names what created it |
| `Interpreter.is_running()` | O(i) | O(1) | Whether an `exec()` or `call()` is running in it now |
| `Interpreter.prepare_main(ns=None, /, **kwargs)` | O(i + k + s + v) | O(k + s) | Copies each value into the interpreter's `__main__`; only shareable values, anything else raises `NotShareableError` |
| `Interpreter.exec(code, /)` | O(i + p + v) | O(p) | Compiles and runs in the interpreter's `__main__`; an uncaught exception comes back as `ExecutionFailed`, not the exception itself |
| `Interpreter.call(callable, /, *args, **kwargs)` | O(i + s + v) | O(s) | Arguments and return value cross by copy, falling back to pickle; blocks the calling thread |
| `Interpreter.call_in_thread(callable, /, *args, **kwargs)` | O(1) | O(1) | Starts a thread that makes the `call()` and discards its result; that thread pays for the `call()` |
| `Interpreter.close()` | O(i + m + v) | O(1) | Finalises and frees everything the interpreter holds; the object is unusable afterwards |
| `del interp`, `Interpreter.__del__()` | O(i + m + v) | O(1) | When this is the last `Interpreter` for an open interpreter `create()` made, in any interpreter, destroys it as `close()` does; otherwise at most O(i) |
| `repr(interp)`, `Interpreter.__repr__()` | O(1) | O(1) | The class and the id: `Interpreter(1)` |
| `hash(interp)`, `Interpreter.__hash__()` | O(1) | O(1) | The id's hash. Each interpreter keeps one live `Interpreter` per id, so `create()` and `list_all()` hand out the same object and equality is identity |
| `pickle.dumps(interp)`, `Interpreter.__reduce__()` | O(1) | O(1) | Pickles the id alone. `pickle.loads()` and `copy.copy()` look it up, O(i), and return the same object; in another interpreter the result keeps the interpreter open as `interp` does. Loading a closed one raises `InterpreterNotFoundError` |

### Queue

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `Queue.put(obj, block=True, timeout=None, *, unbounditems=None)`, `Queue.put_nowait(obj, *, unbounditems=None)` | O(q + s) | O(s) | Stores a copy, or a pickle of anything not shareable. On a full bounded queue `put()` waits and `put_nowait()` raises `QueueFull` |
| `Queue.get(block=True, timeout=None)`, `Queue.get_nowait()` | O(q + s) | O(s) | A copy or unpickled reconstruction; a `Queue` or `Interpreter` resolves to the receiver's one object for that id; `QueueEmpty` when there is none. The timeout is truncated to whole seconds, so under one second a `get()` does not wait |
| `Queue.qsize()`, `Queue.empty()`, `Queue.full()` | O(q) | O(1) | Counters held by the queue |
| `Queue.id` | O(1) | O(1) | The id is what crosses when a queue is sent to another interpreter |
| `Queue.maxsize`, `Queue.unbounditems` | O(q) | O(1) | Read from the queue at most once, then kept on the object |
| `del queue`, `Queue.__del__()` | O(q) | O(1) | Releases this interpreter's hold on the queue; when no interpreter holds it, the queue is destroyed with any items still on it |
| `repr(queue)`, `Queue.__repr__()` | O(1) | O(1) | The class and the id: `Queue(1)` |
| `hash(queue)`, `Queue.__hash__()` | O(1) | O(1) | The id's hash; each interpreter keeps one live `Queue` per id, so equality is identity |
| `pickle.dumps(queue)`, `Queue.__reduce__()` | O(1) | O(1) | Pickles the id alone. `pickle.loads()` and `copy.copy()` return the same object; in another interpreter loading it takes a hold on the queue, O(q) |

### Exceptions

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `interpreters.InterpreterError`, `interpreters.InterpreterNotFoundError` | O(1) | O(1) | The second is raised by a method on a closed interpreter |
| `interpreters.ExecutionFailed`, `ExecutionFailed.excinfo` | O(1) | O(1) | A summary of the uncaught exception - its type name, message and traceback text |
| `str(error)`, `ExecutionFailed.__str__()` | O(t) | O(t) | `t` is the length of the text captured where the exception was raised: the `Type: message` line, then the traceback |
| `interpreters.NotShareableError` | O(1) | O(1) | A value `prepare_main()` cannot copy |
| `interpreters.QueueEmpty`, `interpreters.QueueFull` | O(1) | O(1) | Subclasses of `queue.Empty` and `queue.Full` |

## Creating and Reusing Interpreters

An interpreter is a whole Python runtime, so creating one costs far more than a call into one
that exists. Create a few, reuse them for many calls, and `close()` them when done.

```python
import sys

if sys.version_info >= (3, 14):
    from concurrent import interpreters

    interp = interpreters.create()  # O(v), and a whole runtime
    assert interp in interpreters.list_all()  # O(i)
    assert interpreters.get_main().whence == 'runtime init'
    assert interpreters.get_current().id == interpreters.get_main().id  # O(1)

    for value in range(3):
        assert interp.call(pow, value, 2) == value * value  # reused, O(i + s + v) each

    thread = interp.call_in_thread(pow, 2, 5)  # O(1) here; the result is discarded
    thread.join()
    assert not interp.is_running()  # O(i)

    interp.close()  # O(i + m + v)
    try:
        interp.exec('pass')
    except interpreters.InterpreterNotFoundError:
        pass
    else:
        raise AssertionError('a closed interpreter ran code')
```

## Moving Data Across

### Values Cross as Copies

`prepare_main()`, `call()` and the queues copy what they carry, so each costs the size of the data
and the receiver gets a distinct object; a `memoryview` is the exception, sharing its buffer.
`is_shareable()` looks at the outer type only.

```python
import sys

if sys.version_info >= (3, 14):
    from concurrent import interpreters

    interp = interpreters.create()
    interp.prepare_main(data=b'x' * 1000, label='run')  # O(i + k + s + v)
    interp.exec('size = len(data)')  # O(i + p + v)
    assert interp.call(len, b'x' * 1000) == 1000  # O(i + s + v), s each way

    assert interpreters.is_shareable(([],)) is True  # O(1) - the tuple, not its list
    try:
        interp.prepare_main(nested=([],))
    except interpreters.NotShareableError:
        pass
    else:
        raise AssertionError('a list crossed into another interpreter')

    try:
        interp.exec('raise ValueError("boom")')
    except interpreters.ExecutionFailed as error:
        assert error.excinfo.type.__name__ == 'ValueError'
        assert error.excinfo.msg == 'boom'
    else:
        raise AssertionError('the uncaught exception was lost')
    interp.close()
```

### Queues

A queue is shared by id, so passing one to another interpreter copies only the id. The items on
it are copies, pickled when they are not shareable, so the dict `get()` returns below is a new
object, not the one that was put.

```python
import sys

if sys.version_info >= (3, 14):
    from concurrent import interpreters

    queue = interpreters.create_queue(maxsize=1)  # O(1)
    payload = {'rows': [1, 2, 3]}
    queue.put(payload)  # O(q + s) - pickled, since a dict is not shareable
    assert queue.full() and queue.qsize() == 1  # O(q)

    try:
        queue.put_nowait('more')
    except interpreters.QueueFull:
        pass
    else:
        raise AssertionError('a full queue took another item')

    received = queue.get()  # O(q + s)
    assert received == payload and received is not payload
    assert queue.empty()

    try:
        queue.get(timeout=0.5)  # truncated to 0 seconds: raises at once
    except interpreters.QueueEmpty:
        pass
    else:
        raise AssertionError('an empty queue returned an item')
```

## Common Patterns

### A Worker Interpreter Fed by a Queue

```python
import sys
import threading

if sys.version_info >= (3, 14):
    from concurrent import interpreters

    tasks = interpreters.create_queue()
    results = interpreters.create_queue()
    interp = interpreters.create()
    interp.prepare_main(tasks=tasks, results=results)  # O(i + k + q + v): each queue is sent by id

    worker = threading.Thread(target=interp.exec, args=('''
while (item := tasks.get()) is not None:
    results.put(item * item)
''',))
    worker.start()

    for item in range(5):
        tasks.put(item)  # O(q + s)
    tasks.put(None)
    worker.join()

    assert [results.get() for _ in range(5)] == [0, 1, 4, 9, 16]
    interp.close()
```

## Performance Best Practices

✅ **Do**:

- Create interpreters once and reuse them, or use `concurrent.futures.InterpreterPoolExecutor`,
  which keeps one per worker thread
- Send bytes, strings, numbers and tuples of them: they take the copy path, not pickle
- Close interpreters you are done with: `close()` frees their memory then, not when the last
  `Interpreter` for them goes
- On Linux with glibc, make many small calls from a worker thread rather than the main thread,
  so that each one does not also scan the process's memory mappings

❌ **Avoid**:

- An interpreter per task: `create()` costs more than most small tasks
- Large or deeply nested values sent many times; each crossing copies them again, O(s) each time
- Relying on `is_shareable()` for containers: it does not look inside a tuple
- A sub-second `timeout` on a queue's `get()` or `put()`; it is truncated to zero
- Thousands of queues alive at once: each `put()`, `get()` or `qsize()` walks past every queue
  created after it

## Version Notes

- **Python 3.14+**: Module added

## Related Modules

- **[concurrent.futures](concurrent_futures.md)** - `InterpreterPoolExecutor` runs tasks on a
  pool of these
- **[threading](threading.md)** - `call_in_thread()` returns a `threading.Thread`
- **[multiprocessing](multiprocessing.md)** - Isolation by process instead, with pickling on
  every transfer
- **[pickle](pickle.md)** - The fallback for values that are not shareable
