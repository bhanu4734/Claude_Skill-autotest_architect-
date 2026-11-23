import { IsNotEmpty, IsEmail, IsOptional, Min, Max, MaxLength } from 'class-validator';

export class CreatePatientDto {
  @IsNotEmpty()
  @MaxLength(80)
  name: string;

  @IsOptional()
  @IsEmail()
  email?: string;

  @Min(0)
  @Max(120)
  age: number;
}
