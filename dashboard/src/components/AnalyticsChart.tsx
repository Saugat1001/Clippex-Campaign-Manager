"use client";

import { BarChart, Bar, XAxis, YAxis, CartesianGrid, ResponsiveContainer, Tooltip, Legend, Cell } from 'recharts';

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
        <BarChart
          data={platformData}
          margin={{ top: 20, right: 30, left: 20, bottom: 5 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="#27272a" vertical={false} />
          <XAxis 
            dataKey="name" 
            stroke="#a1a1aa" 
            tick={{ fill: '#a1a1aa', fontSize: 12 }} 
            tickLine={false}
            axisLine={false}
          />
          <YAxis 
            stroke="#a1a1aa" 
            tick={{ fill: '#a1a1aa', fontSize: 12 }} 
            tickLine={false}
            axisLine={false}
            tickFormatter={(value) => value >= 1000 ? `${(value/1000).toFixed(1)}k` : value}
          />
          <Tooltip 
            contentStyle={{ backgroundColor: '#09090b', borderColor: '#27272a', borderRadius: '12px' }}
            itemStyle={{ color: '#fafafa' }}
            cursor={{ fill: '#27272a', opacity: 0.4 }}
            formatter={(value: any) => [Number(value).toLocaleString(), 'Total Views']}
          />
          <Bar dataKey="value" radius={[6, 6, 0, 0]}>
            {platformData.map((entry, index) => (
              <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
