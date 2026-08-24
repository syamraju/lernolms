<!--
	Support. The Figma has the sidebar row but no frame; this keeps to the
	design's card vocabulary and routes to the help channels the app already has
	rather than inventing a ticketing flow that has no backend.
-->
<template>
	<div class="flex h-full min-h-0 flex-col">
		<header
			class="shrink-0 border-b border-[var(--learno-line-soft)] bg-white px-6 py-[22px] lg:px-10"
		>
			<h1
				class="text-[27px] font-semibold leading-[1.2] text-black max-lg:ps-12"
			>
				{{ __('Support') }}
			</h1>
			<p class="mt-1 text-[13px] text-[var(--learno-ink-muted)]">
				{{ __('Get help with your courses, your account, or the platform.') }}
			</p>
		</header>

		<div
			class="learno-scroll min-h-0 flex-1 overflow-y-auto bg-[var(--learno-canvas)] px-6 py-7 lg:px-10"
		>
			<div class="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
				<a
					v-for="channel in channels"
					:key="channel.label"
					:href="safeUrl(channel.href)"
					class="learno-card flex flex-col gap-3 p-6 transition hover:shadow-[var(--learno-shadow)]"
					:target="channel.external ? '_blank' : undefined"
					:rel="channel.external ? 'noopener noreferrer' : undefined"
				>
					<span
						class="grid size-11 place-items-center rounded-full bg-[var(--learno-primary-soft)] text-[var(--learno-primary)]"
					>
						<span :class="[channel.icon, 'size-5']" aria-hidden="true" />
					</span>
					<span
						class="text-[15px] font-semibold text-[var(--learno-ink-strong)]"
					>
						{{ channel.label }}
					</span>
					<span
						class="text-[12px] leading-[1.6] text-[var(--learno-ink-muted)]"
					>
						{{ channel.description }}
					</span>
				</a>
			</div>

			<!-- Say so, rather than leaving a page that promises help and offers a
			     documentation link. An operator reading this knows what to set. -->
			<p
				v-if="!canContact"
				class="mt-5 text-[12px] text-[var(--learno-ink-muted)]"
			>
				{{
					__(
						'No support address has been set up for this site yet. Ask your instructor or administrator for help in the meantime.'
					)
				}}
			</p>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { usePageMeta } from 'frappe-ui'
import { sessionStore } from '@/stores/session'
import { useSettings } from '@/stores/settings'
import { safeUrl } from '@/utils/safeUrl'

usePageMeta(() => ({ title: __('Support') }))

const { brand } = sessionStore()
const settingsStore = useSettings()

// Where a learner's message actually goes. Both mail cards used to build
// `mailto:?subject=...` with no address at all, because the site's contact
// address was interpolated without ever being checked -- on a site that has not
// set one (the default) the card opened a blank compose window addressed to
// nobody. The admin sidebar already gates its own "Contact Us" entry on this
// value; the student shell now applies the same rule.
const contactUrl = computed(() => settingsStore.settings?.data?.contact_us_url)
const contactEmail = computed(
	() => settingsStore.settings?.data?.contact_us_email
)
const canContact = computed(() =>
	Boolean(contactUrl.value || contactEmail.value)
)

function contactHref(subject: string) {
	// A contact page, when the site has one, beats mail: it works for a learner
	// with no mail client configured.
	if (contactUrl.value) return contactUrl.value
	return `mailto:${contactEmail.value}?subject=${encodeURIComponent(subject)}`
}

const channels = computed(() => {
	const list = []

	if (canContact.value) {
		list.push({
			label: __('Email the team'),
			description: __(
				'Questions about a course, your enrolment, or a certificate.'
			),
			icon: 'lucide-mail',
			href: contactHref(__('Help with {0}').format(brand.name || 'Learno')),
			external: Boolean(contactUrl.value),
		})
	}

	list.push({
		label: __('Documentation'),
		description: __('How the platform works, end to end.'),
		icon: 'lucide-book-open',
		href: 'https://docs.frappe.io/learning',
		external: true,
	})

	if (canContact.value) {
		list.push({
			label: __('Report a problem'),
			description: __('Something on a session page is broken or missing.'),
			icon: 'lucide-triangle-alert',
			href: contactHref(__('Issue report')),
			external: Boolean(contactUrl.value),
		})
	}

	return list
})
</script>
