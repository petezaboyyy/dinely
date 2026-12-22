import axios from 'axios'

const api = axios.create({
    baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
    headers: { 'Content-Type': 'application/json' },
    withCredentials: true
})

const readCookie = name => {
    const prefix = `${name}=`
    const cookie = document.cookie.split('; ').find(row => row.trim().startsWith(prefix))
    return cookie ? decodeURIComponent(cookie.slice(prefix.length)) : null
}

api.interceptors.request.use(config => {
    if (config.data instanceof FormData) {
        delete config.headers['Content-Type']
    }

    const sessionType = config.sessionType === 'customer' || config.headers['X-Customer-Token']
        ? 'customer'
        : 'staff'
    config.headers['X-Dinely-Session'] = sessionType

    const token = localStorage.getItem('staff_token')
    if (token && sessionType === 'staff' && !config.headers['X-Customer-Token']) {
        config.headers.Authorization = `Bearer ${token}`
    }

    const csrfStorageKey = sessionType === 'customer' ? 'csrf_token_customer' : 'csrf_token'
    const csrfCookieNames = sessionType === 'customer'
        ? ['csrf_token_customer']
        : ['csrf_access_token', 'csrf_token']
    const localCsrf = localStorage.getItem(csrfStorageKey)
    const csrfCookie = csrfCookieNames.map(readCookie).find(Boolean)

    if (localCsrf) {
        config.headers['X-CSRF-Token'] = localCsrf
    } else if (csrfCookie) {
        config.headers['X-CSRF-Token'] = csrfCookie
    }

    return config
}, error => {
    return Promise.reject(error)
})

export default api
