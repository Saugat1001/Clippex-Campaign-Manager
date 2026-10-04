"use client";

import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, Legend } from 'recharts';

export default function AnalyticsChart({ platformData }: { platformData: { name: string, value: number }[] }) {
  const COLORS = ['#fafafa', '#a1a1aa', '#3f3f46'];
  
  if (!platformData || platformData.length === 0 || platformData.every(d => d.value === 0)) {
    return (
      <div className="w-full h-full min-h-[300px] flex items-center justify-center">
        <p className="text-[#a1a1aa] text-sm">Not enough data to generate chart</p>
      </div>
    );
  }

  return (
    <div className="w-full h-full min-h-[300px] flex items-center justify-center">
      <ResponsiveContainer width="100%" height={300}>
        <PieChart>
          <Pie
            data={platformData}
            cx="50%"
            cy="50%"
            innerRadius={80}
            outerRadius={110}
            paddingAngle={5}
            dataKey="value"
            stroke="none"
          >
            {platformData.map((entry, index) => (
              <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
            ))}
          </Pie>
          <Tooltip 
            contentStyle={{ backgroundColor: '#09090b', borderColor: '#27272a', borderRadius: '12px' }}
            itemStyle={{ color: '#fafafa' }}
            formatter={(value: any) => [Number(value).toLocaleString(), 'Total Views']}
          />
          <Legend 
            verticalAlign="bottom" 
            height={36}
            iconType="circle"
            wrapperStyle={{ fontSize: '13px', color: '#a1a1aa', fontWeight: 500 }}
          />
        </PieChart>
      </ResponsiveContainer>
    </div>
  );
}
