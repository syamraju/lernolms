import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
vi.stubGlobal('__', (t: string) => t)
const { callMock } = vi.hoisted(() => ({ callMock: vi.fn() }))
vi.mock('frappe-ui', () => ({
	call: callMock,
	toast: { success: vi.fn(), error: vi.fn() },
	Badge: { name: 'Badge', props: ['theme'], template: `<span><slot /></span>` },
	Button: { name: 'Button', inheritAttrs: false, props: ['variant','loading','disabled'], template: `<button v-bind="$attrs" :disabled="disabled" @click="$emit('click')"><slot /></button>` },
	Dialog: { name: 'Dialog', props: ['modelValue','options'], template: `<div class="dialog"><slot name="body-content" /><slot name="actions" /></div>` },
}))
import InviteDialog from '@/pages/Batches/components/InviteDialog.vue'

describe('dbg', () => {
	it('dumps', async () => {
		callMock.mockResolvedValueOnce({
			batch: 'b', batch_title: 'B', rows: [{ email: 'a@e.com', verdict: 'new' }],
			counts: { existing: 0, new: 1, already_enrolled: 0, invalid: 0, no_seats: 0 },
			seats_left: null, will_enqueue: false,
		})
		const w = mount(InviteDialog, {
			props: { modelValue: true, batch: 'b' },
			global: { config: { globalProperties: { __: (s: string) => s } as any } },
		})
		await w.find('textarea').setValue('a@e.com')
		const btn = w.findAll('button').find((n) => n.text().includes('Continue'))
		await btn!.trigger('click')
		await flushPromises()
		console.log('CALLS:', JSON.stringify(callMock.mock.calls))
		console.log('HTML:', w.html())
		expect(true).toBe(true)
	})
})
