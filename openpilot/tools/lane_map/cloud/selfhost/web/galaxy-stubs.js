// Galaxy's lane-map.js and navigation-map.js are served here unchanged, for their map and line drawing only. server.py
// answers their other imports (Vue, notices, settings) with this file, as none of the Vue pages are mounted here.
export const GxState = {}
export const GxNotice = {}
export const SettingsPage = {}
export const markRaw = (value) => value
export const requestJson = () => Promise.reject(new Error("Not available on the lane-map host"))
