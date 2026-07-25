import { describe, expect, it } from 'vitest'
import { nextTick, ref } from 'vue'

import { useNodeEvents } from '../src/composables/useNodeEvents'
import type { WsMessage } from '../src/types'


describe('useNodeEvents', () => {
  it('records structured WebSocket events for the active node', async () => {
    const messages = ref<WsMessage[]>([])
    const events = useNodeEvents(messages, ref('analyze'))

    messages.value.push({
      type: 'node_event',
      task_id: 'task-1',
      node_id: 'analyze',
      event: {
        type: 'progress',
        phase: 'build',
        progress: 65,
        message: 'Fixing compile error',
      },
    })
    await nextTick()

    expect(events.activeEvents.value).toEqual([
      {
        type: 'progress',
        phase: 'build',
        progress: 65,
        message: 'Fixing compile error',
        raw: undefined,
      },
    ])
  })

  it('replays persisted JSONL and preserves unknown lines', () => {
    const events = useNodeEvents(ref([]), ref('analyze'))

    events.replayJsonLines(
      'analyze',
      '{"type":"progress","round":2}\nplain adapter output\n',
    )

    expect(events.activeEvents.value[0]).toMatchObject({
      type: 'progress',
      round: 2,
    })
    expect(events.activeEvents.value[1]).toEqual({
      type: 'raw',
      raw: 'plain adapter output',
    })
  })
})
