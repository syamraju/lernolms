import { defineStore } from 'pinia'
import { ref } from 'vue'
import { createResource } from 'frappe-ui'

export const useSettings = defineStore('settings', () => {
	const isSettingsOpen = ref(false)
	const isCommandPaletteOpen = ref(false)
	const activeTab = ref(null)

	// Settings is the desktop dialog and has no route of its own, so it is
	// mounted only inside the desktop sidebar's UserDropdown. On a phone nothing
	// is listening to isSettingsOpen at all, and callers need to know that rather
	// than flip a flag into the void. Settings.vue owns this.
	const isSettingsMounted = ref(false)

	const settings = createResource({
		url: 'lms.lms.api.get_lms_settings',
		auto: true,
		cache: 'LMS Settings',
	})

	const sidebarSettings = createResource({
		url: 'lms.lms.api.get_sidebar_settings',
		cache: 'Sidebar Settings',
		auto: false,
	})

	function loadSidebarSettings(force = false) {
		if (force) return sidebarSettings.reload()
		if (sidebarSettings.data) return Promise.resolve(sidebarSettings.data)
		if (sidebarSettings.loading) return sidebarSettings.promise
		return sidebarSettings.reload()
	}

	const programs = createResource({
		url: 'lms.lms.utils.get_programs',
		auto: false,
	})

	// Same shape as loadSidebarSettings, and for the same reason: AppSidebar's
	// userResource watcher can fire more than once per page load, and a bare
	// `programs.reload()` refetched every time -- two identical POSTs of a query
	// that runs on every page in the app. Callers that genuinely need fresh data
	// pass force.
	function loadPrograms(force = false) {
		if (force) return programs.reload()
		if (programs.data) return Promise.resolve(programs.data)
		if (programs.loading) return programs.promise
		return programs.reload()
	}

	return {
		activeTab,
		isSettingsOpen,
		isSettingsMounted,
		isCommandPaletteOpen,
		programs,
		loadPrograms,
		settings,
		sidebarSettings,
		loadSidebarSettings,
	}
})
