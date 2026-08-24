<template>
	<PageHeader :breadcrumbs="breadcrumbs" />
	<div class="data-import-host">
		<DataImport
			:doctype="route.params.doctype"
			:importName="route.params.importName"
			:doctypeMap="doctypeMap"
		/>
	</div>
</template>
<script setup lang="ts">
import { usePageMeta } from 'frappe-ui'
import { DataImport } from 'frappe-ui/frappe'
import PageHeader from '@/components/Layouts/PageHeader.vue'
import type { Breadcrumb } from '@/types'
import { sessionStore } from '../stores/session'
import { useRoute, useRouter } from 'vue-router'
import { computed, inject, onMounted } from 'vue'

const { brand } = sessionStore()
const route = useRoute()
const router = useRouter()
const user = inject<any>('$user')

onMounted(() => {
	if (!user.data?.is_moderator) {
		router.push({
			name: 'Courses',
		})
	}
})

const doctypeMap = {
	'LMS Course': {
		title: 'Courses',
		listRoute: '/courses',
		pageRoute: `/courses/docname`,
	},
	'LMS Batch': {
		title: 'Batches',
		listRoute: '/batches',
	},
	'LMS Category': {
		title: 'Categories',
		listRoute: '/lms',
	},
}

// Named here rather than taken from the imported component: its own trail is
// internal state we cannot reach, and the page still needs a back link on a
// phone.
const breadcrumbs = computed<Breadcrumb[]>(() => {
	const crumbs: Breadcrumb[] = [
		{ label: __('Data Import'), route: { name: 'DataImportList' } },
	]
	if (route.params.importName) crumbs.push({ label: __('Import') })
	else if (route.params.doctype)
		crumbs.push({ label: String(route.params.doctype) })
	return crumbs
})

usePageMeta(() => {
	return {
		title: __('Data Import'),
		icon: brand.favicon,
	}
})
</script>

<style scoped>
/* frappe-ui's DataImport hard-codes its own sticky header (no slot, no prop to
   turn it off), so suppressing it here is the only way this page gets the
   app's header like every other page.

   Its step indicator is rendered twice, `hidden lg:flex` inside that header and
   a `lg:hidden` copy in the page below it. Hiding the header alone would
   therefore leave a desk with no steps at all, so the in-page copy (matched on
   the width class only it carries) is shown at every width instead. */
.data-import-host :deep(> header) {
	display: none;
}

.data-import-host :deep(.lg\:hidden.w-\[90\%\]) {
	display: flex;
}

/* frappe-ui's DataImport puts its "Search imported files" box next to the
   doctype select in a flex row, but gives the input no basis while the select
   takes the remaining space. The input collapsed to roughly 20px: it still
   focused and still accepted text, but its placeholder and whatever you typed
   were both invisible, so the only way to search imports could not be used.
   Fixed here rather than upstream because the component is vendored. */
.data-import-host :deep(input[type='text']) {
	min-width: 14rem;
	flex: 1 1 14rem;
}
</style>
