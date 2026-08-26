import React from "react";

interface SkillBarProps {
  name: string;
  score: number;
}

const SkillBar: React.FC<SkillBarProps> = ({ name, score }) => {
  return (
    <div style={{ marginBottom: "10px" }}>
      <div style={{ display: "flex", justifyContent: "space-between" }}>
        <span>{name}</span>
        <span>{score}%</span>
      </div>

      <div
        style={{
          height: "8px",
          background: "#eee",
          borderRadius: "4px",
        }}
      >
        <div
          style={{
            width: `${score}%`,
            height: "100%",
            background: "#007bff",
            borderRadius: "4px",
          }}
        />
      </div>
    </div>
  );
};

export default SkillBar;