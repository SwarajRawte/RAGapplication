import { Icon } from './Icon';

export function WorkflowSteps() {
  const steps = [
    { number: '01', icon: 'code' as const, title: 'Add context', detail: 'Optional source code' },
    { number: '02', icon: 'upload' as const, title: 'Upload logs', detail: 'Normalize and correlate' },
    { number: '03', icon: 'incidents' as const, title: 'Review incidents', detail: 'Evidence and actions' },
  ];
  return <ol className="workflow-steps">{steps.map((step, index) => <li key={step.number}>
    <span className="step-icon"><Icon name={step.icon} size={18}/></span>
    <span><small>{step.number}</small><strong>{step.title}</strong><em>{step.detail}</em></span>
    {index < steps.length - 1 && <span className="step-line"/>}
  </li>)}</ol>;
}
