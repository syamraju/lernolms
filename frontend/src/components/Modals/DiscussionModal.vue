<!--
	Start a discussion topic.

	LearnoDialog rather than frappe-ui's Dialog: frappe-ui teleports its dialog
	to <body>, outside the `.learno` subtree that pins the component tokens to
	their light values, so on the student Chats page this opened as a dark navy
	sheet with a blue Post button in the middle of an otherwise light, coral
	product. LearnoDialog carries `.learno` on its own root, so it looks the
	same wherever it is opened from -- the lesson page included.
-->
<template>
	<LearnoDialog
		:open="open"
		:title="singularize(props.title)"
		:width="640"
		:busy="busy"
		@update:open="open = $event"
	>
		<div class="flex flex-col gap-4">
			<div>
				<label
					class="mb-1.5 block text-[12px] text-[var(--learno-ink-muted)]"
					for="discussion-topic-title"
				>
					{{ __('Title') }}
				</label>
				<input
					id="discussion-topic-title"
					v-model.trim="topic.title"
					type="text"
					class="w-full rounded-[var(--learno-r-sm)] border border-[var(--learno-line)] px-4 py-3 text-[14px] outline-none focus:border-[var(--learno-primary)]"
				/>
			</div>
			<div>
				<div class="mb-1.5 text-[12px] text-[var(--learno-ink-muted)]">
					{{ __('Details') }}
				</div>
				<RichTextEditor
					:content="topic.reply"
					@change="(val) => (topic.reply = val)"
					:editable="true"
					:fixedMenu="true"
					editorClass="prose-sm max-w-none border-b border-x border-[var(--learno-line)] rounded-b-[var(--learno-r-sm)] py-1 px-2 min-h-[7rem]"
				/>
			</div>
		</div>

		<template #footer>
			<button
				type="button"
				class="learno-btn learno-btn-primary px-6 py-2.5 text-[13px]"
				:disabled="busy"
				@click="submitTopic"
			>
				<span
					:class="[
						busy ? 'lucide-loader-circle animate-spin' : 'lucide-send',
						'size-4',
					]"
					aria-hidden="true"
				/>
				{{ __('Post') }}
			</button>
		</template>
	</LearnoDialog>
</template>
<script setup>
import { call, toast } from 'frappe-ui'
import { reactive, ref } from 'vue'
import { singularize } from '@/utils'
import { useTelemetry } from 'frappe-ui/frappe'
import LearnoDialog from '@/components/Learno/LearnoDialog.vue'
import RichTextEditor from '@/components/RichTextEditor.vue'

const open = defineModel({ required: true })
const topics = defineModel('reloadTopics')
const emit = defineEmits(['created'])
const { capture } = useTelemetry()

const props = defineProps({
	title: {
		type: String,
		required: true,
	},
	doctype: {
		type: String,
		required: true,
	},
	docname: {
		type: String,
		required: true,
	},
})

const topic = reactive({
	title: '',
	reply: '',
})

// The Post button used to be one of frappe-ui's `actions`, which re-enables
// itself the moment the click handler returns -- so a slow insert could be
// posted twice. Tracked here instead, and cleared only once the round trip is
// over.
const busy = ref(false)

const close = () => {
	open.value = false
}

const submitTopic = () => {
	if (!topic.title) {
		toast.error(__('Title cannot be empty.'))
		return
	}
	if (!topic.reply) {
		toast.error(__('Details cannot be empty.'))
		return
	}
	busy.value = true
	call('frappe.client.insert', {
		doc: {
			doctype: 'Discussion Topic',
			reference_doctype: props.doctype,
			reference_docname: props.docname,
			title: topic.title,
		},
	})
		.then((data) => {
			createReply(data.name)
		})
		.catch((err) => {
			busy.value = false
			toast.error(err.messages?.[0] || err)
			console.error(err)
		})
}

const createReply = (topicName) => {
	call('frappe.client.insert', {
		doc: {
			doctype: 'Discussion Reply',
			topic: topicName,
			reply: topic.reply,
		},
	})
		.then(() => {
			topic.title = ''
			topic.reply = ''
			Promise.resolve(topics.value.reload()).then(() =>
				emit('created', topicName)
			)
			capture('discussion_topic_created')
			close()
		})
		.catch((err) => {
			toast.error(err.messages?.[0] || err)
			console.error(err)
		})
		.finally(() => {
			busy.value = false
		})
}
</script>
