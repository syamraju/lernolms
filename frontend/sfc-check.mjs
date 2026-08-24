import { readFileSync } from 'node:fs'
import { parse, compileScript, compileTemplate } from '@vue/compiler-sfc'

const files = process.argv.slice(2)
let failed = 0
for (const file of files) {
	const source = readFileSync(file, 'utf8')
	try {
		const { descriptor, errors } = parse(source, { filename: file })
		if (errors.length) throw errors[0]
		const id = file
		if (descriptor.script || descriptor.scriptSetup) {
			compileScript(descriptor, { id })
		}
		if (descriptor.template) {
			const res = compileTemplate({
				source: descriptor.template.content,
				filename: file,
				id,
			})
			if (res.errors.length) throw res.errors[0]
		}
		console.log('OK   ' + file)
	} catch (error) {
		failed++
		console.log('FAIL ' + file)
		console.log('     ' + (error.message || String(error)))
	}
}
process.exit(failed ? 1 : 0)
