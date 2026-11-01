import React, { useEffect, useState } from 'react'
import { List, Input, Button, message, Badge, Space } from 'antd'
import { SendOutlined } from '@ant-design/icons'
import useStore from '../../store/useStore'
import { getConversations, getMessages, sendMessage, markMessagesRead } from '../../api'

export default function MessageInbox() {
  const myId = useStore((s) => s.studentId)
  const [convs, setConvs] = useState([])
  const [peer, setPeer] = useState(null)
  const [msgs, setMsgs] = useState([])
  const [text, setText] = useState('')

  const loadConvs = () => {
    getConversations(myId).then((r) => setConvs(r.data.items || []))
  }
  useEffect(loadConvs, [myId])

  const openPeer = async (p) => {
    setPeer(p)
    const r = await getMessages(myId, p.peer_id)
    setMsgs(r.data.items || [])
    await markMessagesRead(myId, p.peer_id)
    loadConvs()
  }

  const send = async () => {
    if (!text.trim() || !peer) return
    await sendMessage(myId, peer.peer_id, text.trim())
    setText('')
    const r = await getMessages(myId, peer.peer_id)
    setMsgs(r.data.items || [])
  }

  return (
    <div style={{ display: 'flex', gap: 16, height: '100%' }}>
      <div style={{ width: 260, flexShrink: 0, overflow: 'auto' }}>
        <List
          dataSource={convs}
          renderItem={(c) => (
            <List.Item onClick={() => openPeer(c)} style={{ cursor: 'pointer' }}>
              <Badge count={c.unread} size="small">
                <div style={{ fontWeight: 600 }}>{c.peer_name}</div>
              </Badge>
            </List.Item>
          )}
        />
      </div>
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', background: '#fff', borderRadius: 12, padding: 16 }}>
        <div style={{ flex: 1, overflow: 'auto', marginBottom: 12 }}>
          {msgs.map((m) => (
            <div key={m.id} style={{ textAlign: m.sender_id === myId ? 'right' : 'left', margin: '8px 0' }}>
              <span style={{ display: 'inline-block', padding: '8px 12px', borderRadius: 10, background: m.sender_id === myId ? '#0EA5E9' : '#F0F2F5', color: m.sender_id === myId ? '#fff' : '#1F2733' }}>
                {m.content}
              </span>
            </div>
          ))}
        </div>
        <Space.Compact style={{ width: '100%' }}>
          <Input value={text} onChange={(e) => setText(e.target.value)} onPressEnter={send} placeholder={peer ? `回复 ${peer.peer_name}` : '选择左侧会话'} />
          <Button type="primary" icon={<SendOutlined />} onClick={send} disabled={!peer}>发送</Button>
        </Space.Compact>
      </div>
    </div>
  )
}
