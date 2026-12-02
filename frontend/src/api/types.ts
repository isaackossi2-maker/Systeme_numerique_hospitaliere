export interface Service { id: number; code: string; nom: string }
export interface PatientResume { id: string; nom: string; prenom: string; date_naissance: string; sexe?: string }
export interface Lit {
  id: number; numero: string; service: Service; en_service: boolean; occupe: boolean;
  patient: { id: string; nom: string; prenom: string } | null; admission_id: string | null;
}
export interface Admission {
  id: string; patient: PatientResume; motif: string; arrivee_le: string; date_conge: string | null;
  affectations: { id: string; lit: string; debut: string; fin: string | null; motif_transfert: string }[];
  lit_actuel: { id: number; libelle: string } | null;
}
export interface Medicament { id: number; libelle: string; principes_actifs: { id: number; nom: string; classe: string }[] }
export interface RendezVous {
  id: string; patient: string; patient_nom: string; medecin: number; medecin_nom: string; debut: string; fin: string;
  type: "presentiel" | "virtuel"; statut: string; motif: string; teleconsultation: string | null;
}
export interface Creneau { debut: string; fin: string; virtuel_permis: boolean }
export interface Clinicien { id: number; nom: string; service: string | null }
