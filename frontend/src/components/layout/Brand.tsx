import { Link } from 'react-router-dom'
import mark from '../../assets/mark.svg'

export function Brand({ compact = false }: { compact?: boolean }) {
  return <Link to="/" className="brand" aria-label="QualityOps AI home">
    <img src={mark} alt="" width="36" height="36" />{!compact && <span>QualityOps <b>AI</b></span>}
  </Link>
}
