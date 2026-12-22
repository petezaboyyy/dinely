import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import axios from 'axios'

export const useStaffStore = defineStore('staff', () => {
    const token = ref(localStorage.getItem('staff_token') || null)
    const role = ref(localStorage.getItem('role') || null)
    const displayName = ref(localStorage.getItem('display_name') || '')
    const storeId = ref(localStorage.getItem('store_id') || null)
    const hasNewOrder = ref(false)
    // Kitchen cards waiting to be cooked; shared by the KDS nav and its Active Orders page
    const activeOrdersCount = ref(0)

    const isLoggedIn = computed(() => !!token.value)

    async function login(username, password, loginStoreId, selectedRole) {
        const body = { username, password }
        if (loginStoreId) body.store_id = Number(loginStoreId)
        if (selectedRole) body.role = selectedRole
        const res = await axios.post('/api/login/local', body, {
            withCredentials: true,
            baseURL: window.location.origin
        })

        role.value = res.data.role.toLowerCase()
        displayName.value = res.data.username
        token.value = 'authenticated'

        localStorage.setItem('role', role.value)
        localStorage.setItem('display_name', res.data.username)
        localStorage.setItem('staff_token', 'authenticated')
        if (res.data.csrf_token) {
            localStorage.setItem('csrf_token', res.data.csrf_token)
        }

        return role.value
    }

    /**
     * Called from /login-success after Google or LINE SSO.
     * The session itself lives in the HttpOnly `jwt` cookie; this only records
     * non-secret display state plus a flag marking that we arrived via SSO.
     * The signed token is deliberately never stored here.
     */
    function setGoogleAuth(googleStoreId, googleRole, name) {
        storeId.value = googleStoreId
        localStorage.setItem('store_id', googleStoreId)
        localStorage.setItem('sso_session', '1')

        if (googleRole) {
            // Registered user — set full auth state
            role.value = googleRole
            displayName.value = name || ''
            token.value = 'authenticated'
            localStorage.setItem('role', googleRole)
            localStorage.setItem('display_name', name || '')
            localStorage.setItem('staff_token', 'authenticated')
        }
    }

    /**
     * Called after successful registration.
     * Sets the admin auth state and stores the CSRF token.
     */
    function setRegistered(username, registeredRole, csrfToken) {
        role.value = registeredRole.toLowerCase()
        displayName.value = username
        token.value = 'authenticated'

        localStorage.setItem('role', role.value)
        localStorage.setItem('display_name', username)
        localStorage.setItem('staff_token', 'authenticated')
        if (csrfToken) {
            localStorage.setItem('csrf_token', csrfToken)
        }
    }

    function setRoleOnly(selectedRole) {
        role.value = selectedRole
        token.value = 'authenticated'
        displayName.value = selectedRole

        localStorage.setItem('role', selectedRole)
        localStorage.setItem('staff_token', 'authenticated')
        localStorage.setItem('display_name', selectedRole)
    }

    function switchRole() {
        // Clear session auth but keep store_id and the SSO flag for role-select
        const keepStoreId = localStorage.getItem('store_id')
        const keepSsoSession = localStorage.getItem('sso_session')

        token.value = null
        role.value = null
        displayName.value = ''

        localStorage.removeItem('staff_token')
        localStorage.removeItem('role')
        localStorage.removeItem('display_name')
        localStorage.removeItem('csrf_token')

        if (keepStoreId) localStorage.setItem('store_id', keepStoreId)
        if (keepSsoSession) localStorage.setItem('sso_session', keepSsoSession)
    }

    function signOut() {
        token.value = null
        role.value = null
        displayName.value = ''
        storeId.value = null
        localStorage.clear()
        window.location.href = '/staff/login'
    }

    return {
        token, role, displayName, storeId, isLoggedIn, hasNewOrder, activeOrdersCount,
        login, signOut, switchRole, setRoleOnly, setGoogleAuth, setRegistered
    }
})
