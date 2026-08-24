/**
 * Guards the student experience's modal scrims.
 *
 * `.learno` does two jobs at once: it declares the student tokens *and* paints
 * the shell's grey ground (`--learno-app`). The dialogs teleport to <body>, so
 * they have to carry `.learno` themselves to get the tokens — which handed
 * their full-viewport scrim an opaque background. The scrim's own `bg-black/40`
 * then darkened that ground instead of the page, and the calendar's Add Events
 * sheet and Book Appointment dialog opened over a flat grey screen with the
 * app nowhere in sight.
 *
 * `.learno-overlay` turns the ground back off. These tests read the real files:
 * the failure is a cascade one, so mounting a component would prove nothing
 * that the stylesheet and the class attribute do not.
 */
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const read = (p: string) => readFileSync(resolve(process.cwd(), p), 'utf8')

const learnoCss = read('src/styles/learno.css')

/** Every element in `source` whose class attribute mentions `learno`. */
function learnoRoots(source: string): string[] {
	return [...source.matchAll(/class="([^"]*\blearno\b[^"]*)"/g)].map(
		(match) => match[1],
	)
}

describe('learno overlay scrim', () => {
	it('turns the shell ground off for overlay roots', () => {
		expect(learnoCss).toMatch(
			/\.learno\.learno-overlay\s*\{[^}]*background-color:\s*transparent/,
		)
	})

	// Same specificity would leave the winner up to file order, which is not
	// something a stylesheet import should decide.
	it('outranks the rule that paints the ground', () => {
		const ground = learnoCss.indexOf('.learno {')
		const overlay = learnoCss.indexOf('.learno.learno-overlay {')
		expect(ground).toBeGreaterThan(-1)
		expect(overlay).toBeGreaterThan(ground)
	})

	it.each([
		['LearnoDialog', 'src/components/Learno/LearnoDialog.vue'],
		['AddEventPanel', 'src/components/Learno/Calendar/AddEventPanel.vue'],
	])('%s scrims itself with learno-overlay', (_name, path) => {
		const scrim = learnoRoots(read(path)).find((cls) =>
			cls.includes('fixed inset-0'),
		)
		expect(scrim).toBeDefined()
		expect(scrim).toContain('learno-overlay')
	})
})

describe('student dialogs', () => {
	// frappe-ui teleports its Dialog to <body>, outside the `.learno` subtree
	// that pins the component tokens to their light values — so one of these
	// opens as a dark navy sheet for anyone whose admin app is in dark mode.
	it.each([
		['NewDirectMessage', 'src/components/Chat/NewDirectMessage.vue'],
		['DiscussionModal', 'src/components/Modals/DiscussionModal.vue'],
	])('%s uses LearnoDialog, not frappe-ui Dialog', (_name, path) => {
		const source = read(path)
		expect(source).toContain('<LearnoDialog')
		expect(source).not.toMatch(/<Dialog[\s>]/)
	})
})

describe('Add Events wording', () => {
	// Figma frame 137:90848 is the authority here, not house style. QA-023 read
	// the plural, the unconditional button label and the placeholder as three
	// mistakes and renamed them; the call went the other way. These pin the
	// design's strings so the rename cannot land quietly a second time.
	const panel = read('src/components/Learno/Calendar/AddEventPanel.vue')

	it.each([
		['the plural title', "__('Add Events')"],
		['the button label', "__('Send Invitations')"],
		['the description placeholder', "__('Write the meet description')"],
	])('keeps %s', (_name, string) => {
		expect(panel).toContain(string)
	})

	// The label is the design's whether or not anyone has been invited, so it
	// must not become a ternary on the participant count.
	it('does not vary the button label by participant count', () => {
		expect(panel).not.toMatch(/participants\?\.length\s*\n?\s*\?/)
	})
})
