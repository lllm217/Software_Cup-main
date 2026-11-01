import React, { useState } from 'react'
import { Modal, Select, InputNumber, Radio, Button, Spin, message, List, Typography, Space } from 'antd'
import { generateTestQuestions, publishTest } from '../../api'
import useStore from '../../store/useStore'

const { Text } = Typography

const CHAPTER_OPTIONS = Array.from({ length: 12 }, (_, i) => ({
  value: `ai_ch${String(i + 1).padStart(2, '0')}`, label: `第${i + 1}章`,
}))

export default function TestBuilderModal({ open, classId, course, onClose, onPublished }) {
  const teacherId = useStore((s) => s.studentId)
  const [source, setSource] = useState('agent')
  const [chapterId, setChapterId] = useState(null)
  const [difficulty, setDifficulty] = useState(3)
  const [questions, setQuestions] = useState([])
  const [loading, setLoading] = useState(false)

  const build = async () => {
    if (!chapterId) { message.warning('请选择章节'); return }
    setLoading(true)
    try {
      const { data } = await generateTestQuestions(teacherId, chapterId, difficulty, source)
      setQuestions(data.questions || [])
    } catch { message.error('出题失败') }
    finally { setLoading(false) }
  }

  const publish = async () => {
    if (questions.length === 0) { message.warning('请先出题'); return }
    const chapterLabel = CHAPTER_OPTIONS.find((o) => o.value === chapterId)?.label || chapterId
    try {
      await publishTest({ teacher_id: teacherId, class_id: classId, title: `${chapterLabel}测试`, course, chapter_id: chapterId, questions })
      message.success('测试已发布')
      onPublished && onPublished()
      onClose()
    } catch { message.error('发布失败') }
  }

  return (
    <Modal title="发布测试" open={open} width={720} onCancel={onClose}
      footer={[
        <Button key="build" onClick={build} loading={loading}>出题</Button>,
        <Button key="publish" type="primary" onClick={publish} disabled={questions.length === 0}>发布</Button>,
      ]}>
      <Radio.Group value={source} onChange={(e) => setSource(e.target.value)} style={{ marginBottom: 12 }}>
        <Radio.Button value="agent">Agent 一键出题</Radio.Button>
        <Radio.Button value="bank">题库按章节抽取</Radio.Button>
      </Radio.Group>
      <Space style={{ marginBottom: 12 }} wrap>
        <Select placeholder="选择章节" style={{ width: 180 }} value={chapterId} onChange={setChapterId} options={CHAPTER_OPTIONS} />
        <span>难度</span>
        <InputNumber min={1} max={5} value={difficulty} onChange={setDifficulty} />
      </Space>
      {loading ? <Spin /> : (
        <List
          size="small"
          dataSource={questions}
          renderItem={(q, i) => (
            <List.Item>
              <Text>{i + 1}. [{q.type}] {q.question}</Text>
            </List.Item>
          )}
        />
      )}
    </Modal>
  )
}
