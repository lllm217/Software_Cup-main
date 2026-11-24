import { useState } from 'react'
import { Alert, Button, Card, message, Popconfirm, Space, Typography } from 'antd'
import { SmileOutlined, ClearOutlined, DeleteOutlined } from '@ant-design/icons'
import FaceCamera from './FaceCamera'
import { faceEnroll, faceUnbind } from '../api'

const { Text } = Typography

/**
 * 「录入人脸」卡片：放入个人资料页 / 教师工作台。
 * 拍 3~5 张（正脸、微左、微右、不同表情），提交即绑定/覆盖当前账号的人脸模板。
 * @param {string} username 当前登录用户名（AUTH_ENABLED=false 时后端回退使用）
 */
export default function FaceEnrollCard({ username, onEnrolled, enrolled = false, onUnbound }) {
  const [shots, setShots] = useState([])
  const [msg, setMsg] = useState(null)
  const [loading, setLoading] = useState(false)
  const [unbinding, setUnbinding] = useState(false)

  const unbind = async () => {
    setUnbinding(true)
    try {
      const { data } = await faceUnbind(username)
      if (data.success) {
        message.success(data.message || '已删除人脸数据')
        onUnbound?.()
      } else {
        setMsg({ type: 'error', text: data.message || '删除失败' })
      }
    } catch {
      setMsg({ type: 'error', text: '删除请求失败，请检查服务是否已启动' })
    } finally {
      setUnbinding(false)
    }
  }

  const onCapture = (blob) => {
    if (shots.length >= 5) {
      setMsg({ type: 'warning', text: '最多 5 张，请直接提交' })
      return
    }
    setShots([...shots, blob])
    setMsg(null)
  }

  const submit = async () => {
    if (shots.length < 3) {
      setMsg({ type: 'warning', text: `还差 ${3 - shots.length} 张（至少 3 张）` })
      return
    }
    setLoading(true)
    try {
      const { data } = await faceEnroll(shots, username)
      if (data.success) {
        message.success(data.message || `录入成功（${data.count} 张）`)
        setShots([])
        setMsg(null)
        onEnrolled?.()
      } else {
        setMsg({ type: 'error', text: data.message || '录入失败' })
      }
    } catch {
      setMsg({ type: 'error', text: '录入请求失败，请检查服务是否已启动' })
    } finally {
      setLoading(false)
    }
  }

  return (
    <Card title={<><SmileOutlined /> 人脸登录</>} size="small">
      <Space direction="vertical" size={12} style={{ width: '100%' }}>
        <Text type="secondary" style={{ fontSize: 13 }}>
          拍 3~5 张人脸照（正脸、微左、微右、不同表情），提交后即可在登录页使用「人脸登录」。
          重复提交会覆盖旧的人脸数据。
        </Text>

        <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
          <FaceCamera onCapture={onCapture} captureLabel={`📷 拍照（${shots.length}/5）`} width={260} />
          <div>
            {shots.map((b, i) => (
              <img key={i} src={URL.createObjectURL(b)} alt={`第${i + 1}张`}
                style={{ width: 84, height: 63, objectFit: 'cover', borderRadius: 4, display: 'block', marginBottom: 6, transform: 'scaleX(-1)' }} />
            ))}
          </div>
        </div>

        <Space wrap>
          <Button type="primary" loading={loading} onClick={submit} disabled={shots.length < 3}>提交录入（{shots.length}）</Button>
          <Button icon={<ClearOutlined />} onClick={() => { setShots([]); setMsg(null) }} disabled={!shots.length}>清空</Button>
          {enrolled && (
            <Popconfirm title="删除已录入的人脸？" description="删除后将无法使用人脸登录，需重新录入。"
              okText="删除" okButtonProps={{ danger: true }} cancelText="取消" onConfirm={unbind}>
              <Button danger icon={<DeleteOutlined />} loading={unbinding}>删除已录入人脸</Button>
            </Popconfirm>
          )}
        </Space>

        {msg && <Alert type={msg.type} message={msg.text} showIcon />}
      </Space>
    </Card>
  )
}
