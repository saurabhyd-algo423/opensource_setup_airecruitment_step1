import "./FeatureCard.scss";
import { 
  FaFileAlt, 
  FaRobot, 
  FaChartBar 
} from "react-icons/fa";

interface Props {
  title: string;
}

const FeatureCard = ({ title }: Props) => {


 const getFeatureData = () => {
    switch (title) {
      case "Resume Screening":
        return {
          icon: <FaFileAlt className="iconbox" />,
          details: [
            "Our AI compares candidate resumes with the job description.",
            "Automatically shortlists the most relevant candidates."
          ]
        };

      case "Conduct AI Interview":
        return {
          icon: <FaRobot className="iconbox" />,
        
          details: [
            "AI conducts structured interviews based on job requirements.",
            "Evaluates communication, confidence, and technical knowledge."
          ]
        };

      case "Report Generation":
        return {
          icon: <FaChartBar className="iconbox" />,
          
          details: [
            "Generates detailed candidate evaluation reports.",
            "Provides bar charts and overall recommendation."
          ]
        };

      default:
        return {
          icon: <FaFileAlt className="iconbox" />,
          points: [],
          details: []
        };
    }
  };

  const { icon,details } = getFeatureData();

  return (
  <div className="feature-card">

    {/* Top Row: Icon + Title */}
    <div className="header">
      <div className="iconbox">
        {icon}
      </div>
      <h3>{title}</h3>
    </div>

    {/* Description Below */}
    <div className="description">
      {details.map((detail, index) => (
        <p key={index}>{detail}</p>
      ))}
    </div>

  </div>
);

};

export default FeatureCard;
