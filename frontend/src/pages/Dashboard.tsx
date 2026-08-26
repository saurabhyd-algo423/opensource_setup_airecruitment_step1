import { useEffect, useState } from "react";
import "./Dashboard.scss";
import Navbar from "../components/Navbar/Navbar";
import FeatureCard from "../components/FeatureCard/FeatureCard";

import robo1 from "../assets/robo.webp";
import robo2 from "../assets/robo2.png"
import robo3 from "../assets/robo3.webp"

const Dashboard = () => {
  const images = [ robo2, robo1, robo3];
  const [currentIndex, setCurrentIndex] = useState(0);

  useEffect(() => {
    const interval = setInterval(() => {
      setCurrentIndex((prevIndex) =>
        prevIndex === images.length - 1 ? 0 : prevIndex + 1
      );
    }, 2000); // 5 seconds

    return () => clearInterval(interval);
  }, []);

  return (
    <div className="dashboard">
      <Navbar />

      <div className="welcome-banner">
        Welcome to AI-Based Recruiting
      </div>

      <div className="image-placeholder">
        <img
          src={images[currentIndex]}
          alt="slider"
          className="dummy-image"
        />
      </div>

      <div className="features">
        <FeatureCard title="Resume Screening" />
        <FeatureCard title="Conduct AI Interview" />
        <FeatureCard title="Report Generation" />
      </div>
    </div>
  );
};

export default Dashboard;
