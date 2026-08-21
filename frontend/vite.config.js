import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import path from 'path'
import { VitePWA } from 'vite-plugin-pwa'
import { viteStaticCopy } from 'vite-plugin-static-copy'

export default defineConfig(async ({ mode }) => {
	const isDev = mode === 'development'
	const frappeui = await importFrappeUIPlugin(isDev)

	const config = {
		define: {
			__VUE_PROD_HYDRATION_MISMATCH_DETAILS__: 'false',
		},
		plugins: [
			frappeui({
				frappeProxy: true,
				lucideIcons: true,
				jinjaBootData: true,
				buildConfig: {
					indexHtmlPath: '../lms/www/_lms.html',
				},
			}),
			vue(),
			VitePWA({
				registerType: 'autoUpdate',
				// Nothing registers the worker, so nothing runs it. It is still
				// built — correctly, and with a real precache — but it is inert
				// until the scope below is sorted out.
				//
				// A service worker only intercepts requests from pages inside its
				// scope, and this one is served from /assets/lms/frontend/, so its
				// scope is that directory. The app is at /lms and the manifest says
				// `"scope": "/lms"` (lms/lms/api.py, get_pwa_manifest), so the
				// worker controlled zero app pages and cached nothing anybody read
				// — while still being one more layer that can serve a stale file.
				//
				// Widening the scope is not a flag: the script has to carry a
				// `Service-Worker-Allowed` header, which means serving it through
				// Frappe rather than as a static asset (the `/{lms}/<path:app_path>`
				// route rule in hooks.py already swallows /lms/sw.js into the SPA),
				// and that in turn needs `inlineWorkboxRuntime` because
				// `importScripts('./workbox-*.js')` cannot resolve from an API path.
				// Three coupled changes, none of them verifiable without installing
				// the PWA in a real browser. Worth doing deliberately, not in
				// passing.
				injectRegister: false,
				devOptions: {
					enabled: false,
				},
				workbox: {
					cleanupOutdatedCaches: true,
					maximumFileSizeToCacheInBytes: 5 * 1024 * 1024,
					// No globDirectory: vite-plugin-pwa defaults it to the build
					// outDir, which is the only path that exists on disk. It used to
					// be set to '/assets/lms/frontend' — the URL the assets are
					// served under, not where they are written — so workbox globbed
					// an absolute filesystem path that is not there, matched nothing,
					// and emitted a service worker precaching zero files while the
					// build printed only a warning.
					globPatterns: ['**/*.{js,css,html,svg}'],
					runtimeCaching: [
						{
							urlPattern: ({ request }) =>
								request.destination === 'document',
							handler: 'NetworkFirst',
							options: {
								cacheName: 'html-cache',
							},
						},
					],
				},
				manifest: false,
			}),
			// pdf.js needs cMaps (JPEG2000/JBIG2 + CJK) and standard_fonts (non-embedded
			// fonts) as sibling assets, or those PDFs render blank and look like a pdf.js
			// bug. Copy them under pdfjs/; PdfBlock.vue points cMapUrl/standardFontDataUrl
			// at `${BASE_URL}pdfjs/...`. Served in dev too (static-copy dev middleware).
			viteStaticCopy({
				targets: [
					{
						src: 'node_modules/pdfjs-dist/cmaps/*',
						dest: 'pdfjs/cmaps',
					},
					{
						src: 'node_modules/pdfjs-dist/standard_fonts/*',
						dest: 'pdfjs/standard_fonts',
					},
				],
			}),
		],
		server: {
			host: '0.0.0.0', // Accept connections from any network interface
			allowedHosts: true,
			// SCORM packages are served by Frappe's SCORMRenderer at /scorm/... .
			// frappeProxy only forwards ^/(desk|app|login|api|assets|files|private),
			// so without this the iframe's /scorm URL hits the SPA fallback and renders
			// blank. The `router` mirrors frappeProxy: Frappe resolves the site from the
			// Host header, so we must forward to http://<site>:8000; a bare 127.0.0.1
			// target makes Frappe 404 with "127.0.0.1 does not exist". (Backend :8000.)
			proxy: {
				'/scorm': {
					target: 'http://127.0.0.1:8000',
					router: (req) =>
						`http://${req.headers.host.split(':')[0]}:8000`,
				},
			},
		},
		resolve: {
			alias: {
				'@': path.resolve(__dirname, 'src'),
			},
			// Force one copy of prosemirror; duplicate copies break tiptap's
			// instanceof checks and crash the list buttons.
			dedupe: [
				'prosemirror-model',
				'prosemirror-state',
				'prosemirror-view',
				'prosemirror-transform',
				'vue',
				'frappe-ui',
			],
		},
		optimizeDeps: {
			include: [
				'feather-icons',
				'tailwind.config.js',
				'highlight.js',
				'plyr',
			],
			exclude: mode === 'production' ? [] : ['frappe-ui'],
		},
	}
	return config
})

async function importFrappeUIPlugin(isDev) {
	if (isDev) {
		try {
			const module = await import('../frappe-ui/vite')
			return module.default
		} catch (error) {
			console.warn(
				'Local frappe-ui not found, falling back to npm package:',
				error.message
			)
		}
	}
	// Fall back to npm package if local import fails
	const module = await import('frappe-ui/vite')
	return module.default
}
