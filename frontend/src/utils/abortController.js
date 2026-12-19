// Shared helpers for cancellable requests.
// A cancelled axios request throws an error named "AbortError"
// (or with code "ERR_CANCELED"). Use isAbortError to distinguish
// a user-initiated cancel from a real failure.

export function createAbortController() {
    return new AbortController();
}

export function isAbortError(error) {
    if (!error) return false;
    if (error.name === "AbortError") return true;
    if (error.code === "ERR_CANCELED") return true;
    if (error.message === "canceled") return true;
    return false;
}
