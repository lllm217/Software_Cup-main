import { useCallback, useEffect, useRef, useState } from 'react'
import { Alert, Button, Select, Space } from 'antd'
import { CameraOutlined, ReloadOutlined } from '@ant-design/icons'

const ERR_TIPS = {
  NotAllowedError: '摄像头权限被拒绝：请点击浏览器地址栏的摄像头图标允许后重试',
  NotFoundError: '未找到摄像头设备',
  NotReadableError: '摄像头被其他程序占用，请关闭后重试',
}

/**
 * 人脸采集组件：预览 + 指引框 + 拍照。
 *
 * @param {Function} onCapture  (blob: Blob) => void  拍照回调，blob 为 JPEG（原始帧，不镜像）
 * @param {string}   captureLabel 拍照按钮文案，默认「📷 拍照」
 * @param {number}   width   预览宽度
 */
export default function FaceCamera({ onCapture, captureLabel = '📷 拍照', width = 320 }) {
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const [ready, setReady] = useState(false)
  const [error, setError] = useState('')
  const [devices, setDevices] = useState([])
  const [deviceId, setDeviceId] = useState(undefined)

  const stop = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop())
      streamRef.current = null
    }
    setReady(false)
  }, [])

  const start = useCallback(
    async (id) => {
      stop()
      setError('')
      const withRes = id
        ? { deviceId: { exact: id }, width: 1280, height: 720 }
        : { width: 1280, height: 720, facingMode: 'user' }
      try {
        let stream
        try {
          stream = await navigator.mediaDevices.getUserMedia({ video: withRes, audio: false })
        } catch (e) {
          if (e.name === 'OverconstrainedError') {
            stream = await navigator.mediaDevices.getUserMedia(id ? { video: { deviceId: { exact: id } } } : { video: true })
          } else {
            throw e
          }
        }
        streamRef.current = stream
        if (videoRef.current) videoRef.current.srcObject = stream
        setReady(true)
        const list = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'videoinput')
        setDevices(list.map((d, i) => ({ value: d.deviceId, label: d.label || `摄像头 ${i + 1}` })))
      } catch (e) {
        setError(ERR_TIPS[e.name] || `摄像头启动失败：${e.message}`)
      }
    },
    [stop],
  )

  // 卸载时释放摄像头
  useEffect(() => () => stop(), [stop])

  const capture = useCallback(async () => {
    const v = videoRef.current
    if (!v || !v.videoWidth) return null
    const canvas = document.createElement('canvas')
    canvas.width = v.videoWidth
    canvas.height = v.videoHeight
    canvas.getContext('2d').drawImage(v, 0, 0)
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.9))
    onCapture?.(blob)
    return blob
  }, [onCapture])

  return (
    <div style={{ width }}>
      <div style={{ position: 'relative', width: '100%', aspectRatio: '4 / 3', background: '#111', borderRadius: 8, overflow: 'hidden' }}>
        <video ref={videoRef} autoPlay playsInline muted style={{ width: '100%', height: '100%', objectFit: 'cover', transform: 'scaleX(-1)' }} />
        {ready && (
          <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', pointerEvents: 'none' }}>
            <div style={{ width: '47%', height: '78%', border: '2px dashed rgba(255,255,255,.75)', borderRadius: '50% 50% 46% 46%' }} />
          </div>
        )}
      </div>

      {error && <Alert type="error" message={error} showIcon style={{ marginTop: 8 }} />}

      <Space style={{ marginTop: 8 }} wrap>
        {!ready ? (
          <Button type="primary" icon={<CameraOutlined />} onClick={() => start(deviceId)}>启动摄像头</Button>
        ) : (
          <Button type="primary" icon={<CameraOutlined />} onClick={capture}>{captureLabel}</Button>
        )}
        {ready && (
          <Button icon={<ReloadOutlined />} onClick={() => start(deviceId)}>重启</Button>
        )}
      </Space>

      {devices.length > 1 && (
        <Select size="small" style={{ width: '100%', marginTop: 8 }} value={deviceId} placeholder="选择摄像头"
          onChange={(v) => { setDeviceId(v); start(v) }} options={devices} />
      )}
    </div>
  )
}
