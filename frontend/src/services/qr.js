const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api'

/**
 * URL of a table's QR image, rendered by our own backend.
 *
 * Every preview used to be built as an api.qrserver.com link with the table's
 * printed qr_token in the query string, which put that token in a third
 * party's access logs next to the store's origin. Anyone holding the token can
 * open a session on the table remotely. This route names the table by id
 * instead, reads the token server-side, and answers only to a signed-in staff
 * session, so the token never leaves the origin that issued it.
 */
export const tableQrUrl = (tableId, size = 300) => {
    if (!tableId) return ''
    return `${API_BASE}/table/${tableId}/qr.png?size=${size}`
}
