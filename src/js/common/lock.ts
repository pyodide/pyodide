/**
 * @returns A new asynchronous lock
 * @private
 */
export function createLock() {
  // This is a promise that is resolved when the lock is open, not resolved when lock is held.
  let _lock = Promise.resolve();

  /**
   * Acquire the async lock
   * @returns A zero argument function that releases the lock.
   * @private
   */
  async function acquireLock() {
    const old_lock = _lock;
    const { promise, resolve: releaseLock } = Promise.withResolvers<void>();
    _lock = promise;
    await old_lock;
    return releaseLock;
  }
  return acquireLock;
}
