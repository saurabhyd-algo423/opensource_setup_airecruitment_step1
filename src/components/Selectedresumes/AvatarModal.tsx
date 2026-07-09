import React, { useState } from "react";
import "./AvtarModal.scss"
import Lisa from "../../assets/Lisa.png";
import Max from "../../assets/max.png";
import Harry from "../../assets/Harry.png"
import Jeff from "../../assets/Jeff.png";
import Lori from "../../assets/Lori.png"
import Meg from "../../assets/Meg.png"

export interface Avatar {
  id: number;
  name: string;
  img: string;
}

interface Props {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (avatar: Avatar) => void;
}

const avatars: Avatar[] = [
  { id: 1, name: "Harry", img: Harry },
  { id: 2, name: "Jeff", img: Jeff },
  { id: 3, name: "Max", img: Max },
  { id: 4, name: "Lisa", img: Lisa },
  { id: 5, name: "Lori", img: Lori },
  { id: 6, name: "Meg", img: Meg },
];

const AvatarModal: React.FC<Props> = ({ isOpen, onClose, onSubmit }) => {
  const [selected, setSelected] = useState<Avatar | null>(null);

  if (!isOpen) return null;

  return (
    <div className="modal-overlay">
      <div className="modal-container">
        <h2>Select Avatar</h2>

        <div className="avatar-grid">
          {avatars.map((avatar) => (
            <div
              key={avatar.id}
              className={`avatar-card ${
                selected?.id === avatar.id ? "selected" : ""
              }`}
              onClick={() => setSelected(avatar)}
            >
              <img src={avatar.img} alt={avatar.name} />
              <p>{avatar.name}</p>
            </div>
          ))}
        </div>

        <div className="modal-actions">
          <button onClick={onClose}>Cancel</button>

          <button
          className="done-btn"
            disabled={!selected}
            onClick={() => selected && onSubmit(selected)}
          >
            Submit
          </button>
        </div>
      </div>
    </div>
  );
};

export default AvatarModal;