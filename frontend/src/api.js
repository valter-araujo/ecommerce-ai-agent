export class ApiError extends Error {
    status;
    constructor(status, message) {
        super(message);
        this.status = status;
    }
}
async function call(path, init) {
    const response = await fetch(path, { headers: { "Content-Type": "application/json" }, ...init });
    if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new ApiError(response.status, body.detail ?? response.statusText);
    }
    return response.json();
}
const post = (path, body) => call(path, { method: "POST", body: JSON.stringify(body) });
export const api = {
    customers: () => call("/api/customers").then((r) => r.customers),
    startSession: (accessCode, customerId) => post("/api/session", { access_code: accessCode, customer_id: customerId }),
    switchCustomer: (sessionId, customerId) => post("/api/session/customer", { session_id: sessionId, customer_id: customerId }),
    chat: (sessionId, message, locale) => post("/api/chat", { session_id: sessionId, message, locale }),
    qrUrl: (sessionId) => call(`/api/qr?session_id=${encodeURIComponent(sessionId)}`).then((r) => r.url),
};
