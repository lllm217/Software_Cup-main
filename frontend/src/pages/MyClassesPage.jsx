import React, { useEffect, useState } from 'react'
import { Card, Button, Input, message, Space, Tag, List, Empty, Modal, Tabs } from 'antd'
import { TeamOutlined, MessageOutlined } from '@ant-design/icons'
import useStore from '../store/useStore'
import { getMyClasses, joinClass, getClassMaterials, getClassTests, getTeacherTest, submitTeacherTest, getMessages, sendMessage, markMessagesRead } from '../api'

export default function MyClassesPage() {
  const studentId = useStore((s) => s.studentId)
  const [classes, setClasses] = useState([])
  const [code, setCode] = useState('')
  const [chat, setChat] = useState(null)          // {teacher_id, name}
  const [materials, setMaterials] = useState([])
  const [tests, setTests] = useState([])
  const [doing, setDoing] = useState(null)         // 正在作答的测试

  const load = () => getMyClasses(studentId).then((r) => setClasses(r.data.items || []))
  useEffect(() => { load() }, [studentId])

  const handleJoin = async () => {
    if (!code.trim()) { message.warning('请输入班级码'); return }
    try {
      const { data } = await joinClass(studentId, code.trim())
      message.success(data.message || '申请已提交')
      setCode('')
      load()
    } catch (e) { message.error(e?.response?.data?.detail || '加入失败') }
  }

  const openClass = async (c) => {
    setChat({ teacher_id: c.teacher_id, name: c.name })
    const [m, t] = await Promise.all([getClassMaterials(c.class_id), getClassTests(c.class_id)])
    setMaterials(m.data.items || [])
    setTests(t.data.items || [])
  }

  return (
    <div style={{ display: 'flex', gap: 16, height: '100%' }}>
      <div style={{ width: 300, flexShrink: 0 }}>
        <Card size="small" title="加入班级" style={{ marginBottom: 12 }}>
          <Space.Compact style={{ width: '100%' }}>
            <Input placeholder="输入班级码" value={code} onChange={(e) => setCode(e.target.value)} onPressEnter={handleJoin} />
            <Button type="primary" icon={<TeamOutlined />} onClick={handleJoin}>加入</Button>
          </Space.Compact>
        </Card>
        <List
          dataSource={classes}
          renderItem={(c) => (
            <List.Item style={{ cursor: 'pointer' }} onClick={() => openClass(c)}>
              <div>
                <div style={{ fontWeight: 600 }}>{c.name}</div>
                <Tag style={{ marginTop: 4 }}>{c.course}</Tag>
              </div>
            </List.Item>
          )}
        />
      </div>
      <div style={{ flex: 1 }}>
        {!chat ? <Empty description="选择左侧班级查看资料与测试" /> : (
          <Card title={chat.name}>
            <Tabs items={[
              {
                key: 'materials', label: '班级资料',
                children: materials.length === 0 ? <Empty description="暂无资料" /> : (
                  <List dataSource={materials} renderItem={(m) => (
                    <List.Item>
                      <a href={`/api/teacher/materials/${m.id}/download`} target="_blank" rel="noreferrer">{m.title}</a>
                    </List.Item>
                  )} />
                ),
              },
              {
                key: 'tests', label: '教师测试',
                children: tests.length === 0 ? <Empty description="暂无测试" /> : (
                  <List dataSource={tests} renderItem={(t) => (
                    <List.Item>
                      <span>{t.title}</span>
                      <Button size="small" onClick={() => setDoing(t)}>参加</Button>
                    </List.Item>
                  )} />
                ),
              },
              {
                key: 'chat', label: '私聊老师',
                children: <ChatPanel studentId={studentId} teacherId={chat.teacher_id} />,
              },
            ]} />
          </Card>
        )}
      </div>
      <TestDoingModal test={doing} studentId={studentId} onClose={() => setDoing(null)} />
    </div>
  )
}

function ChatPanel({ studentId, teacherId }) {
  const [msgs, setMsgs] = useState([])
  const [text, setText] = useState('')
  const load = async () => {
    const r = await getMessages(studentId, teacherId)
    setMsgs(r.data.items || [])
    await markMessagesRead(studentId, teacherId)
  }
  useEffect(() => { load() }, [teacherId])
  const send = async () => {
    if (!text.trim()) return
    await sendMessage(studentId, teacherId, text.trim())
    setText('')
    load()
  }
  return (
    <div style={{ height: 300, display: 'flex', flexDirection: 'column' }}>
      <div style={{ flex: 1, overflow: 'auto', marginBottom: 8 }}>
        {msgs.map((m) => (
          <div key={m.id} style={{ textAlign: m.sender_id === studentId ? 'right' : 'left', margin: '6px 0' }}>
            <span style={{ display: 'inline-block', padding: '6px 10px', borderRadius: 8, background: m.sender_id === studentId ? '#0EA5E9' : '#F0F2F5', color: m.sender_id === studentId ? '#fff' : '#1F2733' }}>{m.content}</span>
          </div>
        ))}
      </div>
      <Space.Compact style={{ width: '100%' }}>
        <Input value={text} onChange={(e) => setText(e.target.value)} onPressEnter={send} placeholder="私聊老师…" />
        <Button type="primary" icon={<MessageOutlined />} onClick={send}>发送</Button>
      </Space.Compact>
    </div>
  )
}

function TestDoingModal({ test, studentId, onClose }) {
  const [questions, setQuestions] = useState([])
  const [answers, setAnswers] = useState({})
  const [result, setResult] = useState(null)
  useEffect(() => {
    if (test) {
      setQuestions([]); setAnswers({}); setResult(null)
      getTeacherTest(test.id).then((r) => setQuestions(r.data.questions || []))
    }
  }, [test])

  const setAnswer = (exId, v) => setAnswers((p) => ({ ...p, [exId]: v }))
  const submit = async () => {
    const payload = Object.entries(answers).map(([ex_id, student_answer]) => ({ ex_id, student_answer }))
    const r = await submitTeacherTest(studentId, test.id, payload)
    setResult(r.data)
  }

  return (
    <Modal title={test?.title} open={!!test} onCancel={onClose} width={720}
      footer={result ? null : <Button type="primary" onClick={submit}>提交</Button>}>
      {result ? (
        <div style={{ textAlign: 'center', padding: 20 }}>
          <h2>正确率 {result.accuracy}%（{result.correct}/{result.total}）</h2>
        </div>
      ) : questions.map((q, i) => (
        <div key={q.ex_id} style={{ marginBottom: 16 }}>
          <div style={{ fontWeight: 600, marginBottom: 6 }}>{i + 1}. [{q.type}] {q.question}</div>
          {(q.options || []).map((op, oi) => (
            <div key={oi}>
              <label>
                <input
                  type={q.type === '多选题' ? 'checkbox' : 'radio'}
                  name={q.ex_id}
                  checked={q.type === '多选题' ? (answers[q.ex_id] || []).includes(oi) : answers[q.ex_id] === oi}
                  onChange={() => {
                    if (q.type === '多选题') {
                      const cur = answers[q.ex_id] || []
                      const next = cur.includes(oi) ? cur.filter((x) => x !== oi) : [...cur, oi]
                      setAnswer(q.ex_id, next)
                    } else {
                      setAnswer(q.ex_id, oi)
                    }
                  }}
                /> {op}
              </label>
            </div>
          ))}
        </div>
      ))}
    </Modal>
  )
}
